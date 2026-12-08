# Capability package alignment: proposed changes

Status: implementation baseline and remaining work. Align capabilities in the workspace
with the format already used by `omron_amr_capabilities`, the reference.
This covers every capability interface, provider and semantic interface, not
just Omron-specific packages. Check runtime contracts against the deployed
robots and current Fabric and Capabilities2 APIs; the reference format is not
evidence of hardware validation or multi-robot compatibility. Paths below are
relative to `src/` unless otherwise stated.

## Current Baseline

* The November 29, 2026 workspace `colcon build` completed all 118 package
  jobs without failures (`log/build_2026-11-29_08-10-59` from the workspace
  root). This supersedes the November 16 focused build evidence. A successful
  build does not verify launch behavior or hardware.
* Eight MoMa semantic interfaces now inherit from AMR, Omron gripper, or TMR
  grasping semantics. The three mobile-manipulator interfaces retain their
  generic parents. The MoMa and Omron gripper command/state semantics still
  declare endpoints in `interface` blocks that the semantic loader does not
  read. The new parents do not change effective endpoint names; deployed
  endpoints and any required `remappings` still need verification.
* At the November 29 check, Capabilities2 (`5609584`), Fabric (`fd2bdcd`),
  Fabric Experience GUI (`d969c80`), and MoMa capabilities (`116ab90`) matched
  their respective upstream branches. Fabric's plan-validation path has been
  exercised; generated-plan selection still needs verification.

## Cascading Semantic Interfaces

Capabilities2 now allows a semantic interface to redefine another semantic
interface in the local workspace. The adopted chains are generic Nav2 -> Omron AMR
-> Omron MoMa, generic gripper -> Omron gripper -> Omron MoMa, and generic
grasping -> TMR grasping -> Omron MoMa. Omron MoMa also specializes the generic
mobile-manipulator interfaces. Dependencies must point from child to parent;
parent packages must not depend on or reference MoMa.

Use a fresh Capabilities2 database; the previous schema is not migrated. The
server resolves the full chain and applies remappings parent first, then
provider last. Discovery prefers direct providers, then providers of the
nearest ancestor. Focused tests cover missing parents and retry, self-cycles,
remapping order, namespace inheritance, and provider selection.

* The server and MoMa packages built successfully. All 17 MoMa plans passed
  static export-reference checks. An isolated server with a fresh database
  discovered 22 expected direct provider bindings across AMR, MoMa, Omron
  gripper, and TMR grasping. No parent provider was advertised for a MoMa
  interface, and no capabilities were started.
* The validation-only shared-catalog smoke test passed all 29 checks: seven
  AMR plans, 17 MoMa plans, four generic Nav2 plans, and rejection of an explicit
  AMR provider on a MoMa waypoint. Fabric opts into generic pairs for plan
  validation; the default catalog used for discovery and generation is
  unchanged. The probe made no prompt calls and left no capabilities running.
  From the sourced colcon workspace root,
  rerun with `python3 src/omron_moma_capabilities/test/check_shared_catalog.py`.
* Rebuild and deploy `GetRunnableSpecs` service clients and the server together
  because the ROS request type gained an `include_generic` field. Managed
  versus external ownership now has a readiness-only Capabilities2 plugin.
  Mocked ROS tests verified zero launch goals or cancellations for external
  acquisition and release, including a provider shared by two bonds. Managed
  cancellation tests still pass. Configure explicit robot-specific provider
  bindings and verify duplicate-stack avoidance in simulation before use;
  the shipped robot launch providers are unchanged.

## AMR Reference And Alignment Scope

* `omron_amr_capabilities/semantic_interfaces/AMRWaypointRunner.yaml` and
  `AMRRobotposeRunner.yaml` redefine the generic Nav2 waypoint and robot-pose
  interfaces. Their matching providers implement those semantic interfaces and
  share the generic `nav2_capabilities/Nav2LaunchRunner` dependency using
  `omron_amr_capabilities/AMRNav2LaunchRunner`.
* The AMR launch provider implements the generic Nav2 launch interface and
  starts `amr_ros/ld250.launch.py`, with RViz disabled and an empty namespace.
  It waits for `planner_server`, `bt_navigator` and the `navigate_to_pose`
  action, each with a 60-second timeout. The launch owns the LD250 hardware
  interface and Nav2 with online SLAM by default. The package exports three
  semantic interfaces (waypoint, robot pose and undocking) and four providers,
  not a separate AMR launch interface or perception provider. `AMRUndockingRunner`
  redefines the generic Nav2 undocking interface, has a matching AMR provider,
  and is explicitly referenced by all seven AMR plans.
* Use the discovered capability-exporting packages below as the starting point,
  including `capabilities2/capabilities2_runner`. Inventory every interface,
  provider and semantic interface, and map each plan reference and dependency
  to its actual exported specification. Migrate each definition that does not already follow
  the AMR reference format, including applicable spec version, registration,
  installation, provider implementation, parameter metadata and dependency
  declarations. Record already-conforming definitions and any blockers; the
  package list below is a starting point, not an exhaustive scope limit.
  Verify navigation launch ownership without starting a duplicate driver.
  Align all other pairs with the same supported registration, naming,
  dependency and readiness conventions where applicable, while preserving each
  generic contract and verifying its own runtime, endpoints and safety limits.
  Do not rename unrelated generic capabilities or fabricate robot-specific
  semantics simply to match AMR names.
* The reference examples are `omron_amr_capabilities/plans/amr_1.xml` through
  `amr_7.xml`; plans 5-7 use the current `FabricGeneratePlanRunner`, which
  automatically queues its result. These are illustrative coordinates, not
  approved robot paths, and no review pause is implied.

## P0: Launch ownership and disabled launch runners

1. **Make launch-backed dependencies operational, without duplicate robot
   stacks.** `nav2_capabilities/providers/Nav2LaunchRunner.yaml` and
   `fp_perception_capabilities/providers/FpPerceptionLaunchRunner.yaml` already
   declare launch providers. The Nav2 `WaypointRunner` and `RobotPoseRunner`
   providers and all four perception runner providers already declare
   `depends_on`; none of those six dependencies is commented out. The
   `capabilities2_runner::LaunchRunner` plugin is registered and the current
   proxy lifecycle is documented in `capabilities2/docs/launch_system.md`.
   Therefore, do not claim these are disabled or simply uncomment them.
   Identify any actually disabled launch-backed providers/dependencies across
   all capability packages, and enable the applicable ones through the existing
   launch proxy. If a necessary provider is missing, design it against the
   owning runtime rather than inventing a launch path.
2. **Configure explicit ownership before enabling automatic launches.** The AMR
  navigation provider starts the hardware and Nav2 stack together. Generic
  Nav2 and perception providers also declare managed launches. For stacks
  started separately, bind dependent capabilities explicitly to a robot-specific
  `ExternalLaunchRunner` provider with verified readiness endpoints. It does
  not start or stop the stack and does not prevent a separately selected
  managed provider from starting a conflicting stack. No shipped robot
  provider opts into external mode yet. Verify duplicate-stack avoidance and
  shutdown ownership in simulation; do not silently start generic stacks on
  live hardware.
3. Configure and test readiness for the selected runtime, including timeout,
   startup failure, shared dependency lifetime, and cancellation. The supported
   `launch_readiness` schema has examples in
   `capabilities2/capabilities2_server/test/test_capabilities_server.cpp`.
   Verify actual endpoint names/types and ROS distribution before choosing
   checks. Update affected provider/interface specs, launch files, package
   dependencies, and docs together in the implementation phase.

### Ownership Baseline And Target

The operator reports that the Omron MoMa, gripper, OnRobot gripper, and TMR
ROS 2 launch files are currently started externally. This describes the deployed
operating model, not the existing provider configuration: shipped launch
providers can still start managed stacks and must not be used as if they were
external bindings. Verify the actual launch composition and endpoints before
changing any deployment.

| Stack | Current ownership | Intended direction |
| --- | --- | --- |
| Omron MoMa | External | Move to explicitly managed ownership after simulation and deployment validation; define the exact process boundary. |
| Gripper and OnRobot grippers | External | Keep external unless a deliberately selected managed deployment replaces the external owner; possible edge-device ownership. |
| TMR ROS 2 | External | Keep external until its deployment and ownership boundary are explicitly changed and verified. |
| Lidar and camera | Verify current owner | Potential edge-device ownership; treat as external to MoMa management when the edge owns them. |

Recommended architecture: one authoritative owner per process and hardware
resource, with explicit managed/external bindings per deployment. Manage the
MoMa stack at a robot or system lifecycle boundary, not automatically on every
short-lived plan bond if that would interrupt persistent services. Keep
edge-owned drivers independently supervised, and make their dependencies
readiness-only from the robot side. Confirm which components each launch file
actually starts before splitting or transferring ownership; an external runner
does not prevent another managed provider from launching the same stack.

Battery observability must be independent of plan and driver handoff. Identify
the authoritative battery publisher and topic, ensure it remains available
across capability acquisition/release and edge restarts, and verify timestamps,
freshness, QoS, namespace, and clock behavior. Represent gaps or stale readings
as unknown rather than inventing continuity. Validate monitoring and attribution
separately; managed ownership alone does not make battery data consistent.

### Simulation Acceptance Steps

1. Inventory each stack's launch composition, robot namespace, endpoints,
  lifecycle owner, dependencies, battery source, and shutdown behavior. Record
  the intended external binding now and the separate future managed MoMa
  profile; verify no process or hardware resource has two owners.
2. Build an isolated ROS domain and fresh capability database using simulated or
  stubbed endpoints and harmless launch processes. Exclude real hardware
  drivers, motion commands, and production robot discovery. Rebuild and source
  the changed server and clients together, and record configuration and logs.
3. Add explicit robot-specific external providers and dependency bindings with
  endpoint names, types, readiness checks, and timeouts verified against the
  selected runtime. Validate the managed MoMa profile separately using only a
  simulated launch. Ensure an external provider cannot accidentally select a
  generic or robot-specific managed launch.
4. Exercise explicit and generated plan selection with both robot catalogs,
  direct and inherited providers, multiple candidates, and conflicting
  dependencies. Check the selected full dependency graph before automatic
  queue/dispatch; reject ambiguous, wrong-robot, or conflicting choices.
5. Test ready, delayed, absent, and lost endpoints; startup failure, timeout,
  cancellation, and shutdown. Observe launch-proxy goals and process counts:
  external acquisition/release must launch and stop nothing; a managed stack
  starts once, waits for readiness, and stops only under its chosen ownership.
6. Test two bonds sharing a dependency, handoff, repeated claims, failed
  acquisition/connect/trigger, bond break, and rollback at every dependency
  stage. Confirm only the failed attempt's claims are released, remaining
  owners keep their stack, and unconfirmed shutdown blocks unsafe restart.
7. Simulate edge restart, delayed or stale battery data, MoMa restart, and
  network loss. Verify readiness recovery, no duplicate driver, continuous
  battery publication where expected, explicit telemetry gaps otherwise, and
  safe shutdown ownership. Capture logs, results, and remaining gaps before
  any separately approved hardware or motion test.

## P0: Robot-specific semantic interfaces

MoMa has its own navigation providers and semantic interfaces that inherit
from AMR semantics; verify runtime interoperability with AMR.
Inventory and align the remaining interface, provider and semantic-interface
specifications across the affected packages. Consider Omron-specific perception, arm,
gripper and mobile-manipulator runners used by example plans. Only add an
interface when it expresses a verified
robot-specific contract or remapping; avoid duplicating generic contracts
without meaningful semantics. Confirm deployed frames, endpoints, names,
limits and namespaces rather than guessing.

Use the supported `spec_type: semantic_interface` / `redefines` format in
`capabilities2/docs/semantic_interfaces.md`; install and register the files
using the mechanism actually supported by the current loader (compare
`capabilities2/capabilities2_server/docs/register.md` with the loader).
Pair each semantic interface with a compatible provider; where launch ownership
differs, provide an explicitly compatible robot-specific provider and dependency
instead of assuming remappings alone control process startup. Update example
plans, package dependencies and documentation to use the chosen pairings.

**Compatibility gate:** Default runnable discovery and generation still hide
generic pairs when semantic children are registered. For semantic interfaces,
discovery prefers direct providers over inherited providers. Fabric plan
validation opts into generic pairs with `GetRunnableSpecs.include_generic`,
so explicitly named generic providers can validate without changing automatic
selection. The 29-check smoke test covers AMR, MoMa, and generic Nav2 plans
with both robots registered. Extend that coverage to the remaining packages
and test generated-plan selection, context-aware selection, dependency
conflicts, lifecycle, and rollback without starting the wrong robot's stack.

## P1: Shared launch wrappers and documentation

* Audit remaining launch wrappers and documentation against the current Fabric
  arguments and default plans. MoMa and Nav2 wrappers already forward the config,
  prompt-tools and launch-proxy options; the generic grasping and gripper
  packages no longer own system wrappers. Fabric Experience is configured by
  `experience.enabled`; do not advertise an unsupported launch switch. Avoid
  restarting servers already started by Fabric's launch.
* `mobile_manipulator_capabilities` has example plans but no launch wrapper.
  Decide whether to add one consistent with its generic ownership boundary or
  document an existing supported way to execute the installed plans. Do not
  create a new robot runtime in this adapter package.
* Audit every capability-exporting package's `package.xml`/`CMakeLists.txt` for dependencies and
  installation of actual launch, plan and provider assets. Add only needed
  dependencies; avoid dependency cycles.

## P1: Plan and interface consistency

* Add a regression check for all shipped plan XML and capability references.
* Use AMR plans 5-7 and the currently supported Fabric generation contract as
  the reference when reconciling obsolete generative examples in other packages.
  Preserve each task, context UUID and `flush` behavior; validate capability
  discovery and generation end-to-end. `FabricGeneratePlanRunner` automatically
  queues its result, so do not imply that it provides an approval pause.
* Audit Fabric interface documentation against the current API;
  `prompt_capabilities/docs/interface.md` still documents `PromptCapabilityRunner`
  and `PromptPlanRunner`. Check documented runner commands against providers.
* `nav2_capabilities/README.md` describes waypoint following, but
  `include/nav2_capabilities/waypoint_runner.hpp` uses
  `/navigate_to_pose` (`NavigateToPose`), hard-coded `map`. Correct the
  documentation and validate frame assumptions for each robot.

## P1: Omron integration

* Verify the Omron README's runtime prerequisites and repair its remaining
  `docs/standalone_testing.md` link. Do not separately start a capabilities
  server already started by Fabric's launch.
* `plans/moma_grasp_2.xml` now uses `joint_1` through `joint_6`; confirm the
  deployed Omron URDF, prefix, planning group and safe joint values before use.
  Likewise validate named poses, Cartesian frame, gripper limits and navigation
  coordinates against the actual robot; do not infer safe motion values.
* `moma_generative_2.xml` through `moma_generative_5.xml` currently repeat the
  same task. Decide and document distinct useful examples or explicitly retain
  duplicates; do not invent hardware behavior. Validate the existing
  mobile-manipulator feasibility/search/execute examples against their interfaces
  and the approved-base-pose policy before use.

## Capability Exporters

The current source manifest scan found the following 13 exporters. These are
review targets, not a list of validated or migrated packages.

| Package | Result and planned focus |
| --- | --- |
| `omron_amr_capabilities` | Ground-truth AMR navigation definitions and plans; validate launch ownership, readiness and shared discovery before reuse. |
| `capabilities2_runner` | Inventory exported runner specifications and preserve their runtime contracts. |
| `nav2_capabilities` | Launch ownership/readiness, wrapper, dependency and accurate action/frame docs. |
| `fp_perception_capabilities` | Launch ownership/config/readiness, wrapper and duplicate-server docs. |
| `fabric_capabilities` | Audit current generation interface docs, examples and wrapper arguments. |
| `prompt_capabilities` | Stale removed-runner docs and wrapper arguments; preserve current prompt contracts. |
| `grasping_capabilities` | Generic interfaces/providers and arm/scene ownership; verify plan references in specialized packages. |
| `gripper_capabilities` | Generic interfaces/providers; validate robot-specific command limits separately. |
| `omron_gripper_capabilities` | Verify semantic remappings, provider pairing and launch ownership. |
| `onrobot_capabilities` | Verify shared RG and VG provider contracts and endpoint references. |
| `tmr_ros2_grasping_capabilities` | Verify specialized grasping provider and launch dependency contracts. |
| `mobile_manipulator_capabilities` | Plan execution entry point and generic adapter validation; no Omron policy inside adapters. |
| `omron_moma_capabilities` | Correct launch/docs, robot-specific plans, dependencies and coordinated examples. |

## Validation and decisions

From the colcon workspace root, run
`python3 src/omron_moma_capabilities/test/check_plan_references.py` (requires
PyYAML). It checks package `plans/` XML files and resolves runner references and
provider dependencies against manifest exports. It reports failures by file and
returns a nonzero exit status on errors. The source baseline is 55 plans,
139 runners, 67 interfaces and 73 providers across 13 exporters, with zero
reference failures. No ROS nodes are started. This does not verify installed
assets, plugin loading, runtime selection or readiness; keep the separate
shared-catalog smoke test for runtime validation.

For every discovered capability, record its old and new format, exported files,
provider pairing, dependent plans and validation outcome; report any skipped
definitions and blockers. Before implementation configure the stated external
baseline and verify the planned managed MoMa boundary, and verify
deployed robot configuration and semantic-interface compatibility strategy;
request user input if these cannot be inferred safely. Run XML parsing and
runner-reference checks for all plan files, targeted
unit/launch tests, affected `colcon build` and `colcon test` packages, and
simulation integration for lifecycle and readiness. Verify generation with
mocked or configured services and UUID context. Hardware motion is a separate,
explicitly approved step after non-motion checks; record unavailable tests and
do not report them as passed. See `implementation_guideline.md` and `ToDo`.