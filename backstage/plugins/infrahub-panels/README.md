# @internal/backstage-plugin-infrahub-panels

The Otter-net portal's own Infrahub panels and the `/racks` page. They read
this demo's DCIM and IPAM schema: `position`, `rack_face`, `interfaces` and
`prefix`. That is why they are in the portal and not in the
[infrahub-backstage](https://github.com/opsmill/infrahub-backstage) packages,
whose README says that views for a particular schema belong in the app.

The panels are built on the hooks and components of
`@opsmill/backstage-plugin-catalog-module-infrahub`: `useInfrahubQuery`,
`useInfrahubNode`, `InfrahubGraph`, `useKindColours` and `useStatusColours`. So
they use the same proxy endpoint, branch picker and Infrahub annotations as the
package's own panels.

## What it adds

| Extension     | Where it appears           | Draws                                   |
| ------------- | -------------------------- | --------------------------------------- |
| Site map      | tab on a site Resource     | The site's services and devices         |
| Racks         | tab on a site Resource     | Every rack at the site, as an elevation |
| Elevation     | card on a rack Resource    | That one rack, front and rear           |
| Ports         | card on a device Resource  | Every interface, coloured by status     |
| IP allocation | card on a Component        | A prefix cell by cell, with the gateway |
| `/racks`      | its own page and nav entry | A searchable rack picker                |

The Trace tab and the Resource pools card come from
`@opsmill/backstage-plugin-catalog-module-infrahub`.

## How the app installs it

```ts
// packages/app/src/App.tsx
import infrahubModule from '@opsmill/backstage-plugin-catalog-module-infrahub/alpha';
import {
  infrahubPanelsModule,
  infrahubPanelsPlugin,
} from '@internal/backstage-plugin-infrahub-panels';

export default createApp({
  features: [
    catalogPlugin,
    infrahubModule,
    infrahubPanelsModule,
    infrahubPanelsPlugin,
  ],
});
```

## Retargeting a panel

Each panel is filtered to the entity kind whose data it can draw, by the
`spec.type` values set in `infrahub.catalog` in `app-config.yaml`. Every
extension's `filter` can be changed from config:

```yaml
app:
  extensions:
    - entity-content:catalog/site-map:
        config:
          filter: { kind: resource, 'spec.type': my-site }
    - entity-card:catalog/prefix-map: false # turns the card off
```

`site-map` and `rack-elevation` are `entity-content:catalog/...`;
`rack-detail`, `device-ports` and `prefix-map` are `entity-card:catalog/...`.
