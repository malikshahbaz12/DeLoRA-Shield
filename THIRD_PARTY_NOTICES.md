# Third-party notices

DeLoRA-Shield is delivered with the libraries below. Each stays under its own licence; the names of
the licences are what the packages declare. Written by `make notices` from the lock files; do not edit
it by hand.

The licence texts travel with the copies: the Python packages carry theirs in the image
(`*.dist-info`), the console serves the ones of its libraries at `/licences.txt`, and the contract
libraries keep theirs in `delora-contracts/lib`.

## Models and data

They are not part of the project. The programs download them from Hugging Face when they are first used.

| What | From | Licence |
|---|---|---|
| DistilBERT | `distilbert-base-uncased` | Apache-2.0 |
| TinyLlama | `TinyLlama/TinyLlama-1.1B-Chat-v1.0` | Apache-2.0 |
| AG News | `fancyzhx/ag_news` | not stated ("unknown" on its page) |

**AG News is for research.** Its authors offer it for research and other non-commercial use, and it names no
licence. An adapter trained on it, such as the ones in our results, should not be sold. For any other use,
train on data you have the rights to. More in the [model card](docs/ai/MODEL_CARD.md).

## Programs in the containers

They run as programs of their own; nothing of them is linked into ours. The images we build contain
Debian or Alpine Linux, Python (PSF-2.0) and Caddy (Apache-2.0), and the local chain contains Foundry (MIT
or Apache-2.0). PostgreSQL (PostgreSQL License), Prometheus (Apache-2.0) and Grafana (AGPL-3.0, unchanged) are
downloaded from their makers.

## Python libraries

| Library | Version | Licence |
|---|---|---|
| accelerate | 1.16.0 | Apache-2.0 |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT |
| aiosignal | 1.4.0 | Apache-2.0 |
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| attrs | 26.1.0 | MIT |
| bitarray | 3.13.0 | PSF-2.0 |
| bitsandbytes | 0.50.2 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| ckzg | 2.1.8 | Apache-2.0 |
| click | 8.5.1 | BSD-3-Clause |
| cloudpickle | 3.1.3 | BSD-3-Clause |
| colorama | 0.4.6 | BSD-3-Clause |
| contourpy | 1.3.3 | BSD |
| cycler | 0.12.1 | BSD |
| cytoolz | 1.2.0 | BSD-3-Clause |
| datasets | 5.2.0 | Apache-2.0 |
| dill | 0.4.1 | BSD |
| eth-abi | 6.0.0 | MIT |
| eth-account | 0.14.0 | MIT |
| eth-hash | 0.8.0 | MIT |
| eth-keyfile | 0.10.0 | MIT |
| eth-keys | 0.8.0 | MIT |
| eth-rlp | 3.0.0 | MIT |
| eth-typing | 6.0.0 | MIT |
| eth-utils | 6.0.0 | MIT |
| fastapi | 0.167.0 | MIT |
| filelock | 4.4.2 | MIT |
| fonttools | 4.69.1 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| h11 | 0.16.0 | MIT |
| hexbytes | 2.0.0 | MIT |
| hf-xet | 1.8.2 | Apache-2.0 |
| httpcore2 | 2.18.1 | BSD-3-Clause |
| httpx2 | 2.18.1 | BSD-3-Clause |
| huggingface-hub | 2.6.0 | Apache-2.0 |
| idna | 3.21 | BSD-3-Clause |
| jinja2 | 3.1.6 | BSD |
| joblib | 1.6.0 | BSD-3-Clause |
| kernels | 0.19.1 | Apache-2.0 |
| kiwisolver | 1.5.1 | BSD |
| mako | 1.4.3 | MIT |
| markdown-it-py | 4.3.0 | MIT |
| markupsafe | 3.0.4 | BSD-3-Clause |
| matplotlib | 3.11.2 | PSF-2.0 |
| mdurl | 0.1.2 | MIT |
| mpmath | 1.3.0 | BSD |
| multidict | 7.3.0 | Apache-2.0 |
| multiprocess | 0.70.19 | BSD |
| narwhals | 2.31.0 | MIT |
| networkx | 3.6.1 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.2 | BSD-3-Clause |
| parsimonious | 0.10.0 | MIT |
| peft | 0.22.0 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| prometheus-client | 0.26.0 | Apache-2.0 AND BSD-2-Clause |
| propcache | 0.5.4 | Apache-2.0 |
| psutil | 7.2.2 | BSD-3-Clause |
| psycopg | 3.3.10 | LGPL-3.0-only |
| psycopg-binary | 3.3.10 | LGPL-3.0-only |
| py-ecc | 8.0.0 | MIT |
| pyarrow | 26.0.1 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pycryptodome | 3.24.1 | BSD-2-Clause AND Unlicense |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyparsing | 3.3.3 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| pyunormalize | 18.0.0 | MIT |
| pywin32 | 312 | PSF-2.0 |
| pyyaml | 6.0.4 | MIT |
| regex | 2026.12.8 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| rlp | 5.0.0 | MIT |
| safetensors | 0.8.0 | Apache-2.0 |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| scipy | 1.17.1 | BSD |
| setuptools | 84.2.1 | MIT |
| shellingham | 1.5.4 | ISC |
| sqlalchemy | 2.1.10 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| sympy | 1.14.0 | BSD |
| threadpoolctl | 3.8.0 | BSD-3-Clause |
| tokenizers | 0.23.3 | Apache-2.0 |
| tomlkit | 0.15.3 | MIT |
| toolz | 1.2.0 | BSD-3-Clause |
| torch | 2.15.0+cpu | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| transformers | 5.27.0 | Apache-2.0 |
| truststore | 0.10.5 | MIT |
| typer | 0.29.3 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.1 | MIT |
| uvicorn | 0.56.0 | BSD-3-Clause |
| web3 | 8.0.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| xxhash | 4.1.0 | BSD-2-Clause |
| yarl | 1.25.1 | Apache-2.0 |

## Libraries of the console

| Library | Version | Licence |
|---|---|---|
| @adraffy/ens-normalize | 1.11.1 | MIT |
| @babel/runtime | 7.29.17 | MIT |
| @dimforge/rapier3d-compat | 0.12.0 | Apache-2.0 |
| @floating-ui/core | 1.8.0 | MIT |
| @floating-ui/dom | 1.8.0 | MIT |
| @floating-ui/react-dom | 2.1.9 | MIT |
| @floating-ui/utils | 0.2.12 | MIT |
| @fontsource/ibm-plex-mono | 5.3.2 | OFL-1.1 |
| @fontsource/ibm-plex-sans | 5.3.1 | OFL-1.1 |
| @hookform/resolvers | 7.0.13 | MIT |
| @mediapipe/tasks-vision | 0.10.17 | Apache-2.0 |
| @monogrid/gainmap-js | 3.7.5 | MIT |
| @noble/ciphers | 1.3.0 | MIT |
| @noble/curves | 1.9.1 | MIT |
| @noble/hashes | 1.8.0 | MIT |
| @noble/post-quantum | 0.4.1 | MIT |
| @radix-ui/react-accessible-icon | 1.2.3 | MIT |
| @radix-ui/react-accordion | 1.3.4 | MIT |
| @radix-ui/react-alert-dialog | 1.2.4 | MIT |
| @radix-ui/react-arrow | 1.1.20 | MIT |
| @radix-ui/react-aspect-ratio | 1.2.3 | MIT |
| @radix-ui/react-avatar | 1.3.4 | MIT |
| @radix-ui/react-checkbox | 1.4.4 | MIT |
| @radix-ui/react-collapsible | 1.2.4 | MIT |
| @radix-ui/react-collection | 1.2.3 | MIT |
| @radix-ui/react-compose-refs | 1.1.7 | MIT |
| @radix-ui/react-context | 1.3.2 | MIT |
| @radix-ui/react-context-menu | 2.4.4 | MIT |
| @radix-ui/react-dialog | 1.3.4 | MIT |
| @radix-ui/react-direction | 1.2.2 | MIT |
| @radix-ui/react-dismissable-layer | 1.2.4 | MIT |
| @radix-ui/react-dropdown-menu | 2.2.4 | MIT |
| @radix-ui/react-focus-guards | 1.2.2 | MIT |
| @radix-ui/react-focus-scope | 1.3.4 | MIT |
| @radix-ui/react-form | 0.3.3 | MIT |
| @radix-ui/react-hover-card | 1.2.4 | MIT |
| @radix-ui/react-id | 1.1.6 | MIT |
| @radix-ui/react-label | 2.1.20 | MIT |
| @radix-ui/react-menu | 2.2.4 | MIT |
| @radix-ui/react-menubar | 1.2.4 | MIT |
| @radix-ui/react-navigation-menu | 1.4.4 | MIT |
| @radix-ui/react-one-time-password-field | 0.2.4 | MIT |
| @radix-ui/react-password-toggle-field | 0.2.4 | MIT |
| @radix-ui/react-popover | 1.3.4 | MIT |
| @radix-ui/react-popper | 1.4.3 | MIT |
| @radix-ui/react-portal | 1.2.3 | MIT |
| @radix-ui/react-presence | 1.1.13 | MIT |
| @radix-ui/react-primitive | 2.2.3 | MIT |
| @radix-ui/react-progress | 1.2.4 | MIT |
| @radix-ui/react-radio-group | 1.5.4 | MIT |
| @radix-ui/react-roving-focus | 1.2.4 | MIT |
| @radix-ui/react-scroll-area | 1.4.3 | MIT |
| @radix-ui/react-select | 2.4.4 | MIT |
| @radix-ui/react-separator | 1.2.3 | MIT |
| @radix-ui/react-slider | 1.6.4 | MIT |
| @radix-ui/react-slot | 1.5.3 | MIT |
| @radix-ui/react-switch | 1.4.4 | MIT |
| @radix-ui/react-tabs | 1.2.4 | MIT |
| @radix-ui/react-toast | 1.3.4 | MIT |
| @radix-ui/react-toggle | 1.2.4 | MIT |
| @radix-ui/react-toggle-group | 1.2.4 | MIT |
| @radix-ui/react-toolbar | 1.2.4 | MIT |
| @radix-ui/react-tooltip | 1.4.4 | MIT |
| @radix-ui/react-use-callback-ref | 1.1.7 | MIT |
| @radix-ui/react-use-controllable-state | 1.3.3 | MIT |
| @radix-ui/react-use-effect-event | 0.0.7 | MIT |
| @radix-ui/react-use-escape-keydown | 1.1.8 | MIT |
| @radix-ui/react-use-is-hydrated | 0.1.5 | MIT |
| @radix-ui/react-use-layout-effect | 1.1.6 | MIT |
| @radix-ui/react-use-previous | 1.1.6 | MIT |
| @radix-ui/react-use-size | 1.1.7 | MIT |
| @radix-ui/react-visually-hidden | 1.2.16 | MIT |
| @radix-ui/utils | 0.0.5 | MIT |
| @react-spring/animated | 9.7.5 | MIT |
| @react-spring/core | 9.7.5 | MIT |
| @react-spring/rafz | 9.7.5 | MIT |
| @react-spring/shared | 9.7.5 | MIT |
| @react-spring/three | 9.7.5 | MIT |
| @react-spring/types | 9.7.5 | MIT |
| @react-three/drei | 9.122.0 | MIT |
| @react-three/fiber | 8.18.0 | MIT |
| @scure/base | 1.2.6 | MIT |
| @scure/bip32 | 1.7.0 | MIT |
| @scure/bip39 | 1.6.0 | MIT |
| @standard-schema/utils | 0.3.0 | MIT |
| @tanstack/query-core | 5.108.7 | MIT |
| @tanstack/react-query | 5.108.7 | MIT |
| @tanstack/react-table | 8.21.3 | MIT |
| @tanstack/react-virtual | 3.14.34 | MIT |
| @tanstack/table-core | 8.21.3 | MIT |
| @tanstack/virtual-core | 3.20.0 | MIT |
| @tweenjs/tween.js | 23.1.3 | MIT |
| @types/draco3d | 1.4.10 | MIT |
| @types/offscreencanvas | 2019.7.3 | MIT |
| @types/prop-types | 15.7.15 | MIT |
| @types/react | 18.3.32 | MIT |
| @types/react-dom | 18.3.7 | MIT |
| @types/react-reconciler | 0.26.7 | MIT |
| @types/react-reconciler | 0.28.9 | MIT |
| @types/stats.js | 0.17.4 | MIT |
| @types/three | 0.187.0 | MIT |
| @types/webxr | 0.5.24 | MIT |
| @use-gesture/core | 10.3.1 | MIT |
| @use-gesture/react | 10.3.1 | MIT |
| abitype | 1.2.3 | MIT |
| base64-js | 1.5.1 | MIT |
| bidi-js | 1.1.0 | MIT |
| buffer | 6.0.3 | MIT |
| camera-controls | 2.10.1 | MIT |
| cookie | 1.1.1 | MIT |
| cross-env | 7.0.3 | MIT |
| cross-spawn | 7.1.2 | MIT |
| csstype | 3.2.4 | MIT |
| detect-gpu | 5.0.70 | MIT |
| detect-node-es | 1.1.0 | MIT |
| draco3d | 1.5.9 | Apache-2.0 |
| eventemitter3 | 5.0.1 | MIT |
| fflate | 0.6.11 | MIT |
| fflate | 0.8.4 | MIT |
| get-nonce | 1.0.1 | MIT |
| glsl-noise | 0.0.0 | MIT |
| hls.js | 1.7.5 | Apache-2.0 |
| ieee754 | 1.2.1 | BSD-3-Clause |
| immediate | 3.0.6 | MIT |
| is-promise | 2.2.2 | MIT |
| isexe | 2.0.0 | ISC |
| isows | 1.0.7 | MIT |
| its-fine | 1.2.5 | MIT |
| js-tokens | 4.0.0 | MIT |
| lie | 3.3.0 | MIT |
| loose-envify | 1.4.0 | MIT |
| lucide-react | 1.90.0 | ISC |
| maath | 0.10.8 | MIT |
| meshline | 3.3.1 | MIT |
| meshoptimizer | 1.1.1 | MIT |
| object-assign | 4.1.1 | MIT |
| openapi-fetch | 0.17.0 | MIT |
| openapi-typescript-helpers | 0.1.0 | MIT |
| ox | 0.16.4 | MIT |
| path-key | 3.1.1 | MIT |
| potpack | 1.0.2 | ISC |
| promise-worker-transferable | 1.0.4 | Apache-2.0 |
| prop-types | 15.8.1 | MIT |
| radix-ui | 1.8.4 | MIT |
| react | 18.3.1 | MIT |
| react-composer | 5.0.3 | MIT |
| react-dom | 18.3.1 | MIT |
| react-hook-form | 7.93.0 | MIT |
| react-is | 16.13.1 | MIT |
| react-reconciler | 0.27.0 | MIT |
| react-remove-scroll | 2.7.2 | MIT |
| react-remove-scroll-bar | 2.3.9 | MIT |
| react-router | 7.18.7 | MIT |
| react-style-singleton | 2.2.3 | MIT |
| react-use-measure | 2.1.7 | MIT |
| require-from-string | 2.0.2 | MIT |
| scheduler | 0.21.0 | MIT |
| scheduler | 0.23.2 | MIT |
| set-cookie-parser | 2.7.3 | MIT |
| shebang-command | 2.0.0 | MIT |
| shebang-regex | 3.0.0 | MIT |
| stats-gl | 2.4.2 | MIT |
| stats.js | 0.17.0 | MIT |
| suspend-react | 0.1.3 | MIT |
| three | 0.170.0 | MIT |
| three | 0.187.0 | MIT |
| three-mesh-bvh | 0.7.8 | MIT |
| three-stdlib | 2.36.1 | MIT |
| troika-three-text | 0.52.5 | MIT |
| troika-three-utils | 0.52.5 | MIT |
| troika-worker-utils | 0.52.0 | MIT |
| tslib | 2.9.1 | 0BSD |
| tunnel-rat | 0.1.2 | MIT |
| typescript | 5.9.3 | Apache-2.0 |
| use-callback-ref | 1.3.3 | MIT |
| use-sidecar | 1.1.3 | MIT |
| use-sync-external-store | 1.7.0 | MIT |
| utility-types | 3.11.0 | MIT |
| viem | 2.58.13 | MIT |
| webgl-constants | 1.1.1 | MIT |
| webgl-sdf-generator | 1.1.1 | MIT |
| which | 2.0.2 | ISC |
| ws | 8.23.1 | MIT |
| zod | 4.6.7 | MIT |
| zustand | 3.7.2 | MIT |
| zustand | 4.5.7 | MIT |
| zustand | 5.1.0 | MIT |

## Libraries of the contracts

| Library | Version | Licence |
|---|---|---|
| forge-std | 1.9.7 | MIT OR Apache-2.0 |
| openzeppelin-contracts | 5.0.2 | MIT |
