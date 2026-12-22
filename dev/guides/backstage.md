# Backstage Portal

An alternative service portal to the Streamlit app, under `backstage/`. Same
Infrahub flow: a request lands on its own branch and opens a proposed change.

## Running it

As part of the stack, which is how a demo should run it:

```bash
invoke backstage-install   # once, installs Node dependencies
invoke backstage-build     # bundle on the host, then the image
invoke start               # brings the backstage service up with the rest
```

Or as a dev server, for working on it, with hot reload:

```bash
invoke backstage           # Ctrl-C to stop
invoke backstage-test      # unit tests
```

Either way it is <http://localhost:3001>; sign in as Guest. Run one at a time,
they want the same port. 3001 because Semaphore already holds 3000.

The dev server puts the frontend on 3001 and the backend on 7007, and reads
`INFRAHUB_ADDRESS` and `INFRAHUB_API_TOKEN` from the environment. In the
container the backend serves the frontend bundle, so 3001 is both, and compose
passes the Infrahub service name instead.

The image copies a bundle built on the host, so `invoke backstage-build` has to
run before compose builds the image — `invoke start --build` alone will use a
stale bundle. `app-config.docker.yaml` layers the container's differences over
`app-config.yaml`: the URLs, an in-memory database, guest sign-in enabled
outside development, and a catalog that drops the scaffolded sample entities.

Backstage is a separate Node/TypeScript workspace with its own `yarn`, prettier
and eslint, so `.yamllint.yml` ignores `/backstage`, and `backstage/.gitignore`
governs what is committed there. Nothing in it is Python.

## How this is packaged

The Infrahub integration comes from the
[infrahub-backstage](https://github.com/opsmill/infrahub-backstage) packages,
installed from npm. The portal uses three of them:

| Package | Installed in | Provides |
| --- | --- | --- |
| `@opsmill/backstage-plugin-catalog-backend-module-infrahub` | `packages/backend` | The entity provider that reads `infrahub.catalog`, and a generated create and change template for each service kind |
| `@opsmill/backstage-plugin-scaffolder-backend-module-infrahub` | `packages/backend` | The scaffolder actions the generated templates run, among them `infrahub:graphql:execute`, `infrahub:generators:await` and `infrahub:catalog:refresh` |
| `@opsmill/backstage-plugin-catalog-module-infrahub` | `packages/app` | The Trace tab, the Resource pools card, the proposed change card, the branch picker, and the hooks and graph component the portal's own panels use |

The package READMEs are the configuration reference. The packages target
Backstage 1.57.3 and Node 24 or 26, so the portal is on the same versions
(`backstage.json`, `packages/backend/Dockerfile`).

The portal's own panels, for this demo's DCIM and IPAM schema, are in
`plugins/infrahub-panels`, a private workspace package. The infrahub-backstage
README says that views which read a particular schema belong in the app, so
they are not in the published packages. They are built on
`useInfrahubQuery`, `useInfrahubNode`, `InfrahubGraph`, `useKindColours` and
`useStatusColours` from the catalog frontend module.

`packages/app` and `packages/backend` hold only what is this demo's own: the
Otter-net theme and branding, the sidebar, the home page, and the lines that
install the packages.

The root `package.json` pins the `@backstage/cli-module-*` packages and
`@backstage/cli-defaults` under `resolutions`, to the versions of Backstage
1.57.3. Without the pins, Yarn resolves newer versions from the next Backstage
release, which need a newer `@backstage/cli-node` than `@backstage/cli`
0.36.8, and every `backstage-cli` command then fails at start-up with
`Cannot read properties of undefined (reading 'join')`. Remove the pins when
the portal moves to the next Backstage release.

### The provider takes its mapping from config

There is no per-kind code in the provider. Which Infrahub kinds become which
entities comes from `infrahub.catalog`; what each entity *says* comes from that
kind's own Infrahub schema. This demo's mapping lives in `app-config.yaml`:

```yaml
infrahub:
  catalog:
    system: infrahub-services
    kinds:
      - { kind: LocationSite, entity: Resource, type: infrahub-site }
      - { kind: LocationRack, entity: Resource, type: infrahub-rack }
      - { kind: DcimGenericDevice, entity: Resource, type: infrahub-device }
    discover:
      - { generic: ServiceGeneric, entity: Component }
```

Three parts of the Infrahub schema carry the weight:

- **`human_friendly_id` names the entity.** Every kind's schema declares it --
  `shortname__value` for a site, `service_identifier__value` for a service.
- **The schema declares the identifier attribute too**, which is how the
  generated template knows which field to look an object up by.
- **Relationship display labels go in the description**, which is where the
  VLAN, prefix and gateway detail on a service comes from.

Two things the generic query has to respect, both pinned by tests: ask each
kind only for the fields its own schema declares, because a kind that lacks a
field fails the *entire* GraphQL query; and key the pencil on a proposed change
being *open*, not on one existing, or a merged change keeps sending the pencil
at the change rather than the change form.

The panels filter on the `spec.type` values the provider emits, so a consumer
who configures different types needs the panels retargeted to match. That needs
no code: every entity extension's `filter` is configurable from
`app-config.yaml`.

### Colours follow the theme

The panels decide which role a colour plays, and the app's theme decides what
that role looks like. `useKindColours` maps roles onto `palette.primary`,
`info`, `success`, `warning` and `secondary`; `useStatusColours` uses
Backstage's `palette.status`. The Otter-net theme fills those slots, so the
rack elevation and the other panels use the Otter-net colours. `cellRole(state)`
in the IP allocation panel says what an address cell means, and the component
maps it to a colour.

`react-router-dom` is a peer dependency of `plugins/infrahub-panels`, not a
regular one. As a regular dependency it resolves to v7 while Backstage is on
v6, and the app then has two router instances.

## Visual panels and pages

The Trace tab and the Resource pools card come from
`@opsmill/backstage-plugin-catalog-module-infrahub`. The other panels and the
`/racks` page are in `backstage/plugins/infrahub-panels/src/`.
`packages/app/src/App.tsx` installs both.

Panels attached to catalog entities:

| Panel | Where | Draws |
| --- | --- | --- |
| Trace | tab on a service | Its allocated objects, from `InfrahubReachableNodes` |
| Site map | tab on a site | Its services and devices |
| Racks | tab on a site | Every rack at the site, as an elevation |
| Elevation | card on a rack | That one rack |
| Ports | card on a device | Every interface, coloured by status, with the service holding it |
| Resource pools | info card on the System | Pool utilisation, split by main and branch |
| IP allocation | card on a service | Its prefix cell by cell, marking the gateway |

And one standalone page, `/racks`, with its own sidebar entry. A page is the
right shape when a view only needs to query Infrahub: nothing has to be
synchronised into the catalog for it to work, which matters for reference data
like racks that nobody owns or searches for. It also shows the pattern to copy:
a light query for the picker, then a second query for the selection only, so the
page cost scales with neither the number of racks nor their contents.

The picker is worth reading before writing another. Typing filters in Infrahub
(`partial_match: true`, `limit: 50`), not in the browser, so the option list
stays the same size whatever the rack count is. Three things follow from that:

- The chosen rack is loaded **by shortname**, and the selected option is built
  from that query rather than found in the current page of options -- otherwise
  a search that excludes it blanks the picker.
- That option is pushed back into the options (`withSelected`), because MUI
  drops a value it cannot find among them.
- `selectOnFocus` is on, so typing replaces the rack's name instead of appending
  to it and matching nothing.

The URL owns the selection (`/racks?rack=bru01-ra`), which makes an elevation a
shareable link.

Panels reach Infrahub from the browser through the Backstage `proxy` plugin, at
the `/infrahub/graphql` endpoint, which adds the API token. The demo uses the
backend token for the proxy too. Outside a demo, the proxy needs a token of its
own from an Infrahub account that can only read, because any signed-in user can
send a mutation through the proxy. Each finds its Infrahub node through the
`infrahub.opsmill.com/id` annotation the provider puts on every entity, which is
why they work for any service kind.

### Branch awareness

The sidebar carries an Infrahub branch picker. Changing it re-queries every
panel and page, and the choice is remembered in `localStorage`. Two details
matter:

- The branch list is always asked of `main`. Asking a deleted branch for the
  list of branches fails, and then nothing could recover the selection — so the
  picker also resets to `main` when the stored branch is no longer there.
- The **catalog is always main**. Entities, their descriptions and the
  pending/live distinction come from the provider polling main; the picker only
  steers live queries. Backstage answers "what exists", Infrahub answers "what
  is changing".

### Gotchas

- **Filters are predicate objects, not strings.** In a filter string a comma
  means OR, so `'kind:resource,spec.type:infrahub-site'` puts the site map on
  every resource. `{ kind: 'resource', 'spec.type': 'infrahub-site' }` ANDs.
- **Colours come from the theme.** Reading `theme.palette` keeps a graph legible
  in both themes; hard-coded white is invisible in the dark one.
- **Traversal depth is the readability dial.** From a service, depth 1 gives 6
  nodes, depth 2 gives 13, depth 3 gives 71 as it fans out through the site. The
  trace uses depth 2 and drops paths that reach a device through the site.
- **`type: 'info'` puts a card beside About**; `'content'` puts it at the bottom
  of the page, under the relations graph.
- **A named page in a module gets no nav item.** It registers fine — the
  visualizer shows it — but the sidebar entry has to be added by hand.
- **A React context from `AppRootWrapperBlueprint` does not apply**, so every
  consumer silently falls back to the default value. The branch store is a
  module-level store with listeners instead, which does not care where anything
  is mounted.

### Tests

`yarn test` covers the prefix arithmetic of the IP allocation panel (including
octet boundaries and the top of the address space), rack capacity, the rack
picker's option list, and that the app renders. The tests of the entity
provider, the scaffolder actions, the Trace tab and the branch picker are in
the infrahub-backstage repository.

## Things worth knowing

A service node is branch agnostic, so a request appears in the catalog on the
next poll, but its branch aware fields — bandwidth, IP package, and everything
the generator allocates — read as null on `main` until the proposed change is
merged. Those services are tagged `pending-change` and marked
`lifecycle: experimental`, and their form prefill carries only the fields
Infrahub can already read.

A change stacked on a request that has not merged is accepted by Infrahub and
then silently discarded: a service created directly on `main` takes a change on
a branch, while one whose `implement_*` branch is still open does not. So a
service with an open proposed change sends its pencil to that proposed change,
which is where a pending request is actually edited, and only a live service
gets the change form.

Ingested entities are provider-owned and cannot be edited in Backstage: the next
poll overwrites any local change. The pencil icon on a service therefore opens
the template in change mode, prefilled from `?formData=`; on a site or a device
it opens the object in Infrahub, which is the only place those can be edited.

The location dropdown is an `EntityPicker` over the ingested sites, so it follows
Infrahub. Because Backstage lowercases entity names and Infrahub's human friendly
id is case-sensitive, the change template reads the real identifier off the entity
with `catalog:fetch` rather than using the entity name.

Provided APIs, Consumed APIs, Depends on components and Has subcomponents stay
empty on a service: Infrahub models network services, not software APIs, and the
things a service depends on are Resources, which is why `Depends on resources` is
the card that fills.

Every device is placed in its site's rack in `data/08_device.yml` (`rack`,
`position`, `rack_face`), and `data/02_racks.yml` loads before it so those
references resolve. The elevations are therefore there on a fresh install rather
than depending on mutations someone ran once.

Graph nodes deep-link to their Infrahub object, built from the entity's own
`backstage.io/view-url` so the browser-facing address is never configured twice.
