import { createApp } from '@backstage/frontend-defaults';
import catalogPlugin from '@backstage/plugin-catalog/alpha';
import infrahubModule from '@opsmill/backstage-plugin-catalog-module-infrahub/alpha';
import {
  infrahubPanelsModule,
  infrahubPanelsPlugin,
} from '@internal/backstage-plugin-infrahub-panels';
import { navModule } from './modules/nav';
import { homeModule } from './modules/home';
import { themeModule } from './modules/theme';

export default createApp({
  features: [
    catalogPlugin,
    navModule,
    themeModule,
    homeModule,
    // The Trace tab and the Resource pools card, which work on any schema.
    infrahubModule,
    // This demo's own panels and the /racks page, for its DCIM and IPAM schema.
    infrahubPanelsModule,
    infrahubPanelsPlugin,
  ],
});
