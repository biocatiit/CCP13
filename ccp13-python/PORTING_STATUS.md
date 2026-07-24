# Porting status

| Component | Functional Python path | Automated tests | Fortran parity |
|---|---:|---:|---:|
| BSL/intensity I/O | Yes | Yes | Format-compatible |
| FD2BSL | Yes | Yes | Pending golden cases |
| FDSCALE | Yes | Yes | Pending golden cases |
| FTOREC | Yes | Yes | Failing strict synthetic tolerance |
| LSQINT | Supplied-reflection workflow | Yes | Pending real/golden cases |

## Blocking parity work

1. Reproduce FTOREC single-precision bin assignment and inverse interpolation
   exactly; investigate the 58 differing bins in the synthetic average case.
2. Generate legacy FD2BSL/FDSCALE goldens despite mixed C/Fortran stdin
   buffering, using a PTY-based harness where necessary.
3. Port DRAGON space-group reflection generation and LSQINT’s exact Bragg and
   continuous profile-selection rules.
4. Characterize each LSQINT background, maximum-entropy, refinement, and output
   branch against redistributable real data.
5. Replace the legacy executable wrapper with a Python legacy-keyword parser.
6. Obtain domain-expert review before a production or `1.0` release.

