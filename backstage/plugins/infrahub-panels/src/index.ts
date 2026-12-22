/**
 * The Otter-net portal's own Infrahub views: the panels and the `/racks` page
 * that read this demo's DCIM and IPAM schema. They are built on the hooks and
 * components of `@opsmill/backstage-plugin-catalog-module-infrahub`, which
 * provides the panels that work on any schema.
 *
 * @packageDocumentation
 */

export {
  infrahubPanelsPlugin as default,
  infrahubPanelsPlugin,
  infrahubPanelsModule,
} from './plugin';
