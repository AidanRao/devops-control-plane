# Image Registry Source Workspace Design

## Goal

Redesign `/image-registries` around one selected image registry at a time.
The page defaults to the first registry, provides a registry switcher, shows a
compact registry overview, and dedicates most of the viewport to repository
and namespace tables.

This change replaces the current expandable registry/namespace/repository
tree. Existing create, edit, delete, detail, health-check, and credential
validation behavior remains in scope and keeps its current API contracts.

## Chosen Approach

Use a single-page registry workspace backed by the existing nested catalog
response.

The alternatives considered were:

1. Keep the current all-registry hierarchy and add tabs inside each registry.
   This preserves the tree but leaves the page visually dense and makes
   filtering ambiguous.
2. Use a selected-registry workspace with local switching. This is the chosen
   approach because it gives repository and namespace tables the most space
   while requiring no new backend endpoint.
3. Give each registry its own route. This makes deep linking explicit but adds
   routing and empty-selection complexity that is unnecessary for the current
   requirement.

## Registry Selection

The top-right registry switcher displays the selected registry name. Clicking
it opens a dropdown containing:

- Every registry returned by the catalog, in API order.
- A selected-state marker for the active registry.
- A final separated action named `新增镜像源`.

When the catalog first loads, the first registry is selected. A successful
registry creation reloads the catalog and selects the newly created registry.
If the selected registry disappears after a reload, selection falls back to
the first available registry.

The selected registry remains local page state. URL persistence and
cross-session persistence are out of scope.

When there are no registries, the page shows a catalog-level empty state with
an `新增镜像源` action instead of the overview and tabs.

## Compact Registry Overview

The overview is a single compact horizontal card directly below the page
header. It contains:

- Registry name.
- Registry type.
- Registry URL.
- Namespace count.
- Repository count.
- An edit-registry action.

There is no refresh button in the overview. The page loads the catalog on
mount, and successful create, update, or delete operations reload it.

Repository count is derived by summing the repositories in all namespaces of
the selected registry. The overview does not invent a registry-level health
state because health currently belongs to namespaces and repositories.

On narrow screens, the overview wraps into multiple rows while keeping counts
and actions legible.

## Content Tabs

A card below the overview contains two tabs:

1. `镜像仓库列表`
2. `命名空间列表`

Each tab label includes its item count. The repository tab is selected by
default. Switching registries preserves the active tab, but resets filters
that no longer produce a meaningful selection.

### Repository Tab

The toolbar contains:

- A text input that filters by repository name, case-insensitively.
- A namespace selector with `全部命名空间` plus every namespace in the
  selected registry.
- An `新增镜像仓库` action.

The repository table flattens repositories from all namespaces in the
selected registry. Its columns are:

- Repository name.
- Namespace.
- Full image address.
- Status.
- Actions.

Status uses the existing `is_healthy` value and renders `正常` or `异常` with
clear green or red treatment. Repository name or the view action navigates to
the existing repository detail route. Existing edit, copy-address, and delete
actions remain available.

The name and namespace filters combine with AND semantics. Changing the
selected registry clears the repository name and namespace filters. If there
are repositories but the current filters match none, the table shows a
filter-specific empty state. If the registry has no repositories, it shows an
empty state with an add-repository action.

When adding a repository from this tab, the namespace field defaults to the
selected namespace filter when one is active. Otherwise, it defaults to the
first namespace. If the selected registry has no namespaces, the add action
explains that a namespace must be created first and directs the user to the
namespace tab.

### Namespace Tab

The namespace toolbar contains an `新增命名空间` action. Namespace search is
not added because it was not requested and namespace lists are expected to be
small.

The namespace table columns are:

- Namespace name.
- Username.
- Repository count.
- Status.
- Actions.

Status uses the existing namespace `is_healthy` value. Existing edit and
delete behavior remains unchanged: an empty namespace can be deleted, while a
non-empty namespace exposes a disabled delete action with the existing
explanation.

Creating a namespace from this tab always fixes `registry_id` to the selected
registry. The dialog no longer offers registries from unrelated sources.

## Data Flow and Component Boundaries

The existing `GET /api/image-registry-catalog` response already includes all
registry, namespace, repository, count, and health fields required by the new
page. No backend contract change is required.

Move pure page-model logic into a focused TypeScript module:

- Select the initial or fallback registry.
- Calculate overview counts.
- Flatten repositories for the selected registry.
- Build namespace filter options.
- Apply repository name and namespace filters.

`ImageRegistryList.vue` owns loading, selected registry ID, active tab,
dialogs, and mutations. The pure model functions remain independent of Vue.
Add a lightweight Vitest setup so selection, flattening, counts, and combined
filtering are covered with test-first development. TypeScript checking and a
production build verify the final component integration.

## Error and Loading States

- Initial loading uses the existing page loading treatment.
- Catalog load failure keeps the page usable and shows the existing error
  message.
- Mutation failure keeps its dialog open, preserves entered values, and shows
  the backend detail message.
- Mutation success closes the dialog, reloads the catalog, and preserves the
  selected registry when possible.
- Empty catalog, empty repository list, filtered repository list, and empty
  namespace list use distinct messages and relevant creation actions.

## Responsive Behavior

The page header and compact overview wrap on small screens. Table cards become
horizontally scrollable below their minimum readable width. The overview must
remain substantially shorter than the list card so that the tables dominate
the viewport at common desktop sizes.

## Verification

- The first registry is selected after initial load.
- The switcher lists all registries and ends with `新增镜像源`.
- Switching registries updates overview counts and both tables.
- The overview has no refresh button.
- Repository filtering works by name, namespace, and both together.
- Repository and namespace tables display explicit health status columns.
- Add actions are scoped to the selected registry.
- Existing repository-detail navigation, editing, copying, and deletion still
  work.
- Existing namespace editing and guarded deletion still work.
- Empty and error states are distinct and actionable.
- Frontend model unit tests pass.
- `npm run build` succeeds.
