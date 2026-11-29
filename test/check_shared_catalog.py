"""Run from the colcon workspace root with install/setup.bash sourced."""

import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import rclpy
from capabilities2_msgs.srv import GetRunningCapabilities
from fabric_msgs.srv import ValidatePlan
from prompt_msgs.srv import Embedding, Prompt, Tokenize


def call(node, service, name, request):
    client = node.create_client(service, name)
    try:
        if not client.wait_for_service(timeout_sec=15):
            raise RuntimeError(f'Service unavailable: {name}')
        future = client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=15)
        if not future.done():
            raise RuntimeError(f'Service timed out: {name}')
        return future.result()
    finally:
        node.destroy_client(client)


def stop(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def validate(node, label, xml, expected):
    response = call(node, ValidatePlan, '/fabric/plan/validate', ValidatePlan.Request(plan=xml))
    passed = response.completed and response.valid == expected
    print(f'{label}: {"PASS" if passed else "FAIL"}: {response.message}')
    return passed


def main():
    install = Path('install').resolve()
    shares = {package: install / package / 'share' / package for package in (
        'omron_amr_capabilities', 'omron_moma_capabilities', 'nav2_capabilities')}
    os.environ['ROS_DOMAIN_ID'] = os.environ.get('FABRIC_VALIDATION_DOMAIN_ID', '167')
    os.environ['ROS_AUTOMATIC_DISCOVERY_RANGE'] = 'LOCALHOST'
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        starter = directory / 'empty.xml'
        starter.write_text('<Plan/>', encoding='utf-8')
        cap_server = install / 'capabilities2_server/lib/capabilities2_server/capabilities2_server_node'
        fabric_server = install / 'fabric_server/lib/fabric_server/fabric_server'
        blocked = ('ready', 'establish_bond', 'use_capability', 'free_capability',
                   'trigger_capability', 'connect_capability')
        overrides = [arg for service in blocked for arg in (
            '-p', f'capability_client.services.{service}:=/validation_disabled/{service}')]
        commands = [
            [cap_server, '--ros-args', '-r', '__node:=capabilities', '-p',
             f'db_file:={directory}/catalog.sqlite3', '-p', f'package_paths:=[{install}]'],
            [fabric_server, '--ros-args', '--params-file',
             shares['omron_moma_capabilities'] / 'config/fabric_config.yaml',
             '-p', f'plan_file_path:={starter}', *overrides],
        ]
        processes = []
        with (directory / 'servers.log').open('w+') as log:
            try:
                rclpy.init()
                node = rclpy.create_node('shared_catalog_validation')
                prompt_calls = []

                def stub_prompt(request, response):
                    prompt_calls.append(type(request).__name__)
                    return response

                for service, name in ((Prompt, 'prompt'), (Embedding, 'embedding'), (Tokenize, 'tokenizer')):
                    node.create_service(service, f'/prompt/{name}', stub_prompt)
                for command in commands:
                    processes.append(subprocess.Popen(command, cwd=temp, stdout=log, stderr=log))
                results = []
                for share in shares.values():
                    plans = sorted((share / 'plans').glob('*.xml'))
                    if not plans:
                        raise RuntimeError(f'No installed plans under {share}')
                    for plan in plans:
                        results.append(validate(node, plan.name, plan.read_text(encoding='utf-8'), True))

                mismatch = ET.parse(shares['omron_moma_capabilities'] / 'plans/moma_nav2_1.xml')
                waypoint = next(runner for runner in mismatch.iter('Runner')
                                if runner.get('interface') == 'omron_moma_capabilities/MoMaWaypointRunner')
                waypoint.set('provider', 'omron_amr_capabilities/AMRWaypointRunner')
                results.append(validate(node, 'AMR provider for MoMa waypoint',
                                        ET.tostring(mismatch.getroot(), encoding='unicode'), False))
                running = call(node, GetRunningCapabilities, '/capabilities/get_running_capabilities',
                               GetRunningCapabilities.Request())
                if running.running_capabilities:
                    raise RuntimeError('Capabilities were started during validation')
                if prompt_calls:
                    raise RuntimeError(f'Unexpected prompt requests: {prompt_calls}')
                print(f'{sum(results)}/{len(results)} checks passed; no capabilities running')
                return 0 if all(results) else 1
            except Exception:
                log.seek(0)
                print('\n'.join(log.read().splitlines()[-35:]))
                raise
            finally:
                if rclpy.ok():
                    rclpy.shutdown()
                for process in reversed(processes):
                    stop(process)


if __name__ == '__main__':
    raise SystemExit(main())