import DnsIcon from '@material-ui/icons/Dns';
import {
  createFrontendModule,
  createFrontendPlugin,
  PageBlueprint,
} from '@backstage/frontend-plugin-api';
import {
  EntityCardBlueprint,
  EntityContentBlueprint,
} from '@backstage/plugin-catalog-react/alpha';

/**
 * The panels that read this demo's DCIM and IPAM schema. Each is filtered to
 * the entity kind whose data it can draw, so a panel never appears on a page
 * with nothing to show. The Trace tab and the Resource pools card come from
 * `@opsmill/backstage-plugin-catalog-module-infrahub`.
 */

const siteMapTab = EntityContentBlueprint.make({
  name: 'site-map',
  params: {
    path: '/site-map',
    title: 'Site map',
    filter: { kind: 'resource', 'spec.type': 'infrahub-site' },
    loader: () => import('./panels/SiteMap').then(m => <m.SiteMap />),
  },
});

const rackElevationTab = EntityContentBlueprint.make({
  name: 'rack-elevation',
  params: {
    path: '/racks',
    title: 'Racks',
    filter: { kind: 'resource', 'spec.type': 'infrahub-site' },
    loader: () =>
      import('./panels/RackElevation').then(m => <m.RackElevation />),
  },
});

/** The same drawing on a rack's own page, showing just that rack. */
const rackCard = EntityCardBlueprint.make({
  name: 'rack-detail',
  params: {
    type: 'content',
    filter: { kind: 'resource', 'spec.type': 'infrahub-rack' },
    loader: () =>
      import('./panels/RackElevation').then(m => <m.RackElevation />),
  },
});

const devicePortsCard = EntityCardBlueprint.make({
  name: 'device-ports',
  params: {
    type: 'content',
    filter: { kind: 'resource', 'spec.type': 'infrahub-device' },
    loader: () => import('./panels/DevicePorts').then(m => <m.DevicePorts />),
  },
});

const prefixMapCard = EntityCardBlueprint.make({
  name: 'prefix-map',
  params: {
    type: 'content',
    filter: { kind: 'component' },
    loader: () => import('./panels/PrefixMap').then(m => <m.PrefixMap />),
  },
});

/**
 * A standalone page, with its own nav entry and no catalog entity behind it.
 * The right shape for a view that only needs to query Infrahub.
 */
const racksPage = PageBlueprint.make({
  params: {
    path: '/racks',
    title: 'Racks',
    icon: <DnsIcon />,
    noHeader: true,
    loader: () => import('./pages/RacksPage').then(m => <m.RacksPage />),
  },
});

/**
 * Its own plugin rather than a module extension, so the page gets the default
 * page id for the plugin and therefore a sidebar entry.
 */
export const infrahubPanelsPlugin = createFrontendPlugin({
  pluginId: 'infrahub',
  extensions: [racksPage],
});

export const infrahubPanelsModule = createFrontendModule({
  pluginId: 'catalog',
  extensions: [
    siteMapTab,
    rackElevationTab,
    rackCard,
    devicePortsCard,
    prefixMapCard,
  ],
});
