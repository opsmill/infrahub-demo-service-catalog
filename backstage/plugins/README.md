# The plugins folder

`infrahub-panels` holds the Otter-net portal's own Infrahub panels and the
`/racks` page. They read this demo's DCIM and IPAM schema, so they are part of
the portal rather than of a published package.

The rest of the Infrahub integration comes from the
[infrahub-backstage](https://github.com/opsmill/infrahub-backstage) packages,
installed from npm. `dev/guides/backstage.md` at the repository root lists
them.
