# Frontend FSD Refactor Design

Date: 2026-06-28

## Context

The frontend is still early in development, but several parts are already becoming hard to change safely:

- `frontend/src/api/deployments.ts` mixes projects, networks, services, deployments, image builds, and container runtime APIs.
- Route pages under `frontend/src/views` contain both page orchestration and business workflows.
- Shared components under `frontend/src/components` include page widgets, business features, entity views, and generic UI mixed together.
- Reusable logic is scattered across `utils`, `composables`, page-local functions, and feature model files.
- Some FSD-like slices already exist under `frontend/src/features`, so the project has a natural migration path.

The user selected a full migration, not a compatibility-first migration. The project can accept breaking internal import paths because it is still in early R&D.

## Goals

- Reorganize the frontend by Feature-Sliced Design (FSD).
- Keep existing behavior and visual appearance unchanged unless a change is required by the refactor.
- Remove the old horizontal business-bearing directories: `views`, `components`, `api`, `stores`, `composables`, and `utils`.
- Split API clients and DTO/domain types by business entity.
- Reduce repeated infrastructure code for time formatting, error parsing, clipboard handling, and API response handling.
- Add import boundary enforcement so future changes do not erode the architecture.
- Prefer well-maintained npm/GitHub packages for generic frontend infrastructure when future requirements can be directly covered by them.

## Non-Goals

- Do not redesign UI, interaction flows, layout, or visual language.
- Do not replace or consolidate the current icon packages during this refactor.
- Do not change backend API contracts.
- Do not introduce a state-management rewrite unless a moved module already depends on Pinia.
- Do not add broad product features while migrating structure.

## Target Structure

```text
frontend/src/
  app/
    providers/
    router/
    styles/
  pages/
    agents/
    agent-detail/
    projects/
    project-detail/
    service-create/
    service-detail/
    deployment-detail/
    image-build-detail/
    image-registries/
    image-repository-detail/
    error/
  widgets/
    sidebar/
    terminal-console/
    terminal-sessions/
    service-detail/
    agent-detail/
  features/
    services/
      create/
      config/
      deploy/
      build/
      runtime/
    image-registries/
      manage/
      repository-detail/
    agents/
      remark/
      commands/
    projects/
      manage/
      networks/
  entities/
    agent/
    command/
    deployment/
    image-build/
    image-registry/
    project/
    project-network/
    service/
    terminal-session/
  shared/
    api/
    config/
    lib/
    ui/
```

`main.ts` may remain the Vite entrypoint, but it should delegate app setup to `app/providers`. The router moves to `app/router`.

## Dependency Rules

FSD layers may only depend downward:

```text
app -> pages -> widgets -> features -> entities -> shared
```

Rules:

- `app` wires providers, router, global styles, and bootstrapping only.
- `app/router` imports pages only.
- `pages` compose widgets, features, entities, and shared utilities.
- `widgets` compose features, entities, and shared utilities.
- `features` depend on entities and shared utilities.
- `entities` depend on shared utilities only.
- `shared` has no business dependencies.
- Each slice should expose a small public API through `index.ts` where it materially improves import clarity.
- Avoid arbitrary deep imports across slices. Internal files remain private unless exported by the slice.

Boundary enforcement should be added through ESLint. `eslint-plugin-boundaries` is preferred because it models architectural element rules directly. If that is too much for the current tooling, `eslint-plugin-import` with restricted paths is an acceptable smaller step.

## API and Model Split

The current `src/api/*.ts` files should be removed. API clients and types move to entity slices:

```text
entities/
  project/
    api/projectApi.ts
    model/types.ts
  project-network/
    api/projectNetworkApi.ts
    model/types.ts
  service/
    api/serviceApi.ts
    model/types.ts
  deployment/
    api/deploymentApi.ts
    model/types.ts
  image-build/
    api/imageBuildApi.ts
    model/types.ts
  image-registry/
    api/imageRegistryApi.ts
    model/types.ts
  agent/
    api/agentApi.ts
    model/types.ts
  terminal-session/
    api/terminalSessionApi.ts
    model/types.ts
  command/
    api/commandApi.ts
    model/types.ts
```

`shared/api/http.ts` owns:

- the axios instance,
- SSO login redirect handling,
- base timeout and base URL settings,
- generic HTTP helpers that are not tied to a business entity.

`shared/api/types.ts` may own common response shapes such as `ItemsResponse<T>` and pagination responses. Business-specific response payloads stay in entity slices.

## Component Ownership

Use the component's domain meaning to choose its layer:

- `pages/*`: route-level pages. They own route params, high-level loading orchestration, and page layout composition.
- `widgets/sidebar`: the application sidebar.
- `widgets/service-detail`: service detail page composition, including header/sidebar/tab layout if the component is not a single user action.
- `widgets/terminal-console` and `widgets/terminal-sessions`: terminal panels that combine terminal-session entities and command features.
- `features/services/create`: the service creation wizard and its model.
- `features/services/config`: service configuration editing forms and section models.
- `features/services/deploy`: deployment trigger UI and form logic.
- `features/services/build`: image build trigger UI, branch selection, and build-list actions.
- `features/services/runtime`: container start/stop/restart/delete, runtime refresh, logs refresh, and resource history refresh.
- `features/image-registries/manage`: registry, namespace, and repository create/update/delete workflows.
- `features/image-registries/repository-detail`: image tag sync and repository detail transformations.
- `features/agents/remark`: agent remark editing.
- `features/agents/commands`: common command and command history actions.
- `features/projects/manage`: project create/update flows.
- `features/projects/networks`: project network create/update/delete flows.
- `entities/*/ui`: small business-entity views that do not perform a full user workflow.
- `shared/ui`: business-agnostic UI only, such as empty state, copy button, loading/error block, or generic status indicator. If a component names a domain concept, it should not live in `shared/ui`.

## Shared Utilities and Reuse

The refactor should consolidate repeated infrastructure:

- `shared/lib/time.ts`: parse backend timestamps, normalize UTC strings without timezone suffixes, format absolute time, relative time, and chart time labels.
- `shared/lib/errors.ts`: expose `getErrorMessage(error, fallback)` and related helpers.
- `shared/lib/clipboard.ts`: expose a copy helper or wrap VueUse clipboard behavior.
- `shared/api`: centralize common response handling patterns such as `items ?? []`.

Clipboard handling can use VueUse's `useClipboard` when adding or changing copy behavior. Date formatting can use VueUse helpers where useful, but backend timestamp normalization must stay in a project wrapper because the backend currently returns some UTC timestamps without explicit timezone suffixes.

For future changes, generic frontend capability should be checked against npm/GitHub before implementing by hand. Examples include clipboard state, shortcuts, polling, virtual lists, drag and drop, form validation, charts, terminal helpers, and WebSocket utilities. A package should be adopted when it is maintained, reasonably small for the use case, and fits the FSD boundaries. A custom implementation is acceptable when the behavior is domain-specific, the package would distort architecture, or the dependency is not maintained.

The current icon packages and icon selections are not part of this refactor. Move imports as needed when files move, but do not replace icon libraries or individual icons.

## Migration Sequence

1. Create the FSD directory structure and move router, providers, and global style entrypoints under `app`.
2. Create `shared/api/http.ts`, `shared/api/types.ts`, `shared/lib/time.ts`, `shared/lib/errors.ts`, and `shared/lib/clipboard.ts`.
3. Split `src/api/deployments.ts` into project, project-network, service, deployment, image-build, and runtime-related entity APIs.
4. Split agents, image registries, terminal sessions, and commands APIs into their entity slices.
5. Move existing route views into `pages/*` and update the router to import only from pages.
6. Move composite components into `widgets/*`.
7. Move business action components and models into `features/*`.
8. Move small entity display components and entity-specific pure model helpers into `entities/*`.
9. Replace repeated local time, error, clipboard, and response handling with shared utilities.
10. Update all imports to respect the FSD dependency rules.
11. Remove the old horizontal directories once empty.
12. Add ESLint import boundary enforcement.
13. Run frontend tests and build verification.

## Testing Strategy

- Preserve existing unit tests and move them with their owning slice.
- Add focused tests for shared utilities:
  - timestamp parsing and formatting,
  - error message extraction,
  - clipboard helper fallback behavior if a custom wrapper is used.
- Keep existing feature model tests under the feature slice that owns the model.
- Run `npm test` and `npm run build` from `frontend`.
- If ESLint is added, add a script such as `npm run lint` and include it in verification.

## Acceptance Criteria

- Existing user-facing behavior and visual appearance are unchanged.
- `frontend/src/views`, `frontend/src/components`, `frontend/src/api`, `frontend/src/stores`, `frontend/src/composables`, and `frontend/src/utils` no longer carry business code.
- Router imports route components from `pages/*` only.
- Entity APIs are split by business entity and no longer share one large cross-domain API module.
- Shared time, error, clipboard, and API response helpers replace duplicated page-local implementations.
- FSD dependency rules are enforced by tooling.
- Current frontend tests pass.
- `npm run build` passes.

## Risks and Mitigations

- Large import churn can hide behavior regressions. Mitigate by moving files with minimal internal edits first, then consolidating utilities in focused commits.
- Full migration may touch files with existing uncommitted backend work. Mitigate by scoping frontend changes and avoiding unrelated backend files.
- Boundary tooling may require new dev dependencies. Mitigate by starting with the smallest rule set that catches layer violations.
- Shared utility extraction can accidentally change date/time display behavior. Mitigate with unit tests that cover timezone-less UTC strings.
