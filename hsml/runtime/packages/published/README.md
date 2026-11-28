# Published package metadata
`hhs-package.json` and `NOTICES.txt` exactly as they are inside the ZIPs published on GameBanana (one folder per variant).
The templates one level up can produce slightly different metadata (descriptions; the Armory template declares the Sync
dependency, the published Armory packages do not). The DLLs are identical either way. To reproduce a published ZIP, package the
built DLL with these files. HSML itself ignores `hhs-package.json`; only the retired Manager read it.
