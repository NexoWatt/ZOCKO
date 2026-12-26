# Offline emulation engines

Both browser bundles are kept byte-identical to their npm packages. No external
script or ROM is downloaded by the build. ZOCKO suppresses the JSNES source map
comment in the embedded HTML and provides its own input, timing and drawing.

* [jsnes 3.1.0](https://github.com/bfirsh/jsnes) · dist/jsnes.min.js · Apache-2.0 · Ben Firshman
* [@neil-morrison44/gameboy-emulator 1.3.0](https://github.com/neil-morrison44/gameboy-emulator) · dist/gameboy.js · ISC per package.json · Robert Louie and contributors

License texts in ../../third-party are included in every build.
No BIOS, boot ROM or commercial games are included.

SHA-256 of the distribution files

```
8a3a19e756eaa43b0c29d6b187b5a0df3b787df28564d4b2091729fa67550564  gameboy.js
40ed877a459f65623587d40da179d361555276ec6997fa0c39f265017643c282  jsnes.min.js
```
