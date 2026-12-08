"""Check source workspace capability references without starting ROS (requires PyYAML)."""

import argparse
from collections import defaultdict
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml


EXPORT_TYPES = {
    'capability_interface': 'interface',
    'semantic_capability_interface': 'semantic_interface',
    'capability_provider': 'provider',
}


def package_manifests(source):
    for directory, children, files in os.walk(source):
        if 'COLCON_IGNORE' in files:
            children.clear()
            continue
        children[:] = sorted(child for child in children if not child.startswith('.'))
        if 'package.xml' in files:
            yield Path(directory) / 'package.xml'
            children.clear()


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a nonempty string')
    return value.strip()


def load_spec(path, kind):
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('spec_type') != kind:
        raise ValueError(f'expected spec_type: {kind}')
    name = required_text(data.get('name'), 'name')
    if kind == 'semantic_interface':
        data['redefines'] = required_text(data.get('redefines'), 'redefines')
    if kind == 'provider':
        data['implements'] = required_text(data.get('implements'), 'implements')
        dependencies = data.get('depends_on', {})
        if not isinstance(dependencies, dict):
            raise ValueError('depends_on must be a mapping')
        for interface, binding in dependencies.items():
            required_text(interface, 'dependency interface')
            if not isinstance(binding, dict):
                raise ValueError(f'dependency {interface} must declare a provider')
            required_text(binding.get('provider'), f'dependency {interface} provider')
    return name, data


def check(source, report):
    interfaces = {}
    providers = {}
    plans = []
    exporter_count = 0
    for manifest in package_manifests(source):
        plans.extend(sorted((manifest.parent / 'plans').rglob('*.xml')))
        try:
            package = ET.parse(manifest).getroot()
            package_name = required_text(package.findtext('name'), 'package name')
        except (ET.ParseError, OSError, ValueError) as error:
            report(manifest, 'invalid manifest', str(error))
            continue
        exports = [entry for entry in package.findall('./export/*') if entry.tag in EXPORT_TYPES]
        exporter_count += bool(exports)
        for entry in exports:
            kind = EXPORT_TYPES[entry.tag]
            relative = (entry.text or '').strip()
            path = manifest.parent / relative
            if not relative or not path.is_file():
                report(manifest, 'missing spec', f'{entry.tag}: {relative!r}')
                continue
            try:
                name, data = load_spec(path, kind)
            except (OSError, ValueError, yaml.YAMLError) as error:
                report(path, 'invalid spec', str(error))
                continue
            reference = f'{package_name}/{name}'
            registry = providers if kind == 'provider' else interfaces
            if reference in registry:
                report(path, 'duplicate spec', reference)
                continue
            registry[reference] = path, data

    def ancestry(interface):
        chain = []
        while interface in interfaces and interface not in chain:
            chain.append(interface)
            interface = interfaces[interface][1].get('redefines')
            if interface is None:
                return chain, None
        return chain, interface

    for interface, (path, _) in interfaces.items():
        chain, unresolved = ancestry(interface)
        if unresolved in chain:
            report(path, 'semantic cycle', ' -> '.join([*chain, unresolved]))
        elif unresolved is not None:
            report(path, 'missing interface', f'{interface} redefines chain ends at {unresolved}')

    by_interface = defaultdict(set)
    for provider, (path, spec) in providers.items():
        interface = spec['implements']
        if interface not in interfaces:
            report(path, 'missing interface', f'{provider} implements {interface}')
        elif ancestry(interface)[1] is None:
            by_interface[interface].add(provider)

    def check_pair(path, label, interface, provider, *, plan_runner=False):
        chain, unresolved = ancestry(interface)
        if not chain:
            report(path, 'missing interface', f'{label}: {interface or "<unspecified>"}')
        missing_provider = provider is not None and provider not in providers
        if missing_provider:
            report(path, 'missing provider', f'{label}: {provider or "<empty>"}')
        if not chain or unresolved is not None or missing_provider:
            return
        if plan_runner:
            candidates = next((by_interface[ancestor] for ancestor in chain if by_interface[ancestor]), set())
        else:
            candidates = {candidate for implemented, bindings in by_interface.items()
                          if implemented in chain or interface in ancestry(implemented)[0]
                          for candidate in bindings}
        if provider is not None and provider not in candidates:
            report(path, 'incompatible pair',
                   f'{label}: {provider} implements {providers[provider][1]["implements"]}; '
                   f'eligible for {interface}: {", ".join(sorted(candidates)) or "none"}')
        elif provider is None and not candidates:
            report(path, 'missing provider', f'{label}: no runnable provider for {interface}')

    for provider, (path, spec) in providers.items():
        for interface, binding in spec.get('depends_on', {}).items():
            check_pair(path, f'{provider} dependency', interface, binding['provider'])

    runner_count = 0
    for plan in plans:
        try:
            root = ET.parse(plan).getroot()
            if root.tag != 'Plan':
                raise ValueError('expected a <Plan> root')
        except (ET.ParseError, OSError, ValueError) as error:
            report(plan, 'invalid plan', str(error))
            continue
        for index, runner in enumerate(root.iter('Runner'), 1):
            runner_count += 1
            check_pair(plan, f'Runner #{index}', runner.get('interface'), runner.get('provider'),
                       plan_runner=True)
    return exporter_count, len(interfaces), len(providers), len(plans), runner_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=Path(__file__).resolve().parents[2],
                        help='colcon source directory (defaults to the enclosing src directory)')
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_dir():
        parser.error(f'not a directory: {source}')
    failures = []

    def report(path, category, detail):
        failures.append(f'{path.relative_to(source)}: {category}: {detail}')

    exporters, interfaces, providers, plans, runners = check(source, report)
    if not plans or not exporters:
        report(source, 'empty audit', 'expected both shipped plans and capability exports')
    for failure in sorted(failures):
        print(failure)
    print(f'{plans} plan(s), {runners} runner(s), {interfaces} interface(s), '
          f'{providers} provider(s), {exporters} exporter(s); {len(failures)} failure(s)')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())