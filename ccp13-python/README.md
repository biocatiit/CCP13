# ccp13-fibre

Headless Python implementations of the CCP13 FTOREC, LSQINT, FDSCALE,
and FD2BSL programs.

The package is under active scientific validation. See
[`../CCP13_BUILD_AND_VALIDATION.md`](../CCP13_BUILD_AND_VALIDATION.md)
for build, usage, and comparison instructions.

## CCP13 application inventory

The legacy repository contains 16 application groups. Some groups produce more
than one executable, so there are approximately 23 runnable artifacts when GUI
variants and helper programs are counted separately. `software/libs` is an
additional shared-library component rather than an application.

“Separately buildable” below describes the practical state of the source in
this repository. “Partial” means that the application has its own build
boundary, but its historical build recipe or external dependencies require
repair on a current system.

| Application group | Main artifacts | Headless/CLI? | Separately buildable? | Python-port status |
|---|---|---|---|---|
| `bsl` | `bsl` | No; uses X11 graphics | Partial; the supplied Linux Makefile compiles objects but does not link a runnable program | Not in current scope |
| `bsl2ascii` | `bsl2ascii` | Yes | Yes; builds directly with GCC, although the source has serious 32-bit assumptions and warnings | Not in current scope |
| `bslplot` | Java plotting application | No; Swing/AWT GUI | Partial; obsolete Java paths and build recipe need modernization | Not in current scope |
| `corfunc` | `corfunc.jar`, `extrapolate`, `ftransform`, `extract_par`, `tropus` | Yes for the four Fortran engines; the Java application is a GUI | Yes after replacing historical `g77` commands and resolving the Java dependencies | Not in current scope |
| `movie` | `Movie` | Yes; console application | Partial; independent legacy C/C++ build that needs modernization | Not in current scope |
| `o2a` | `o2a` | Yes | Yes; builds directly with GCC, with the same 32-bit and warning concerns as `bsl2ascii` | Not in current scope |
| `otoko` | `otoko`, `xotoko` | Terminal/non-X and X11 variants | Partial; supplied build targets HP-UX and depends on unavailable Ghost graphics libraries | Not in current scope |
| `fdscale` | `fdscale`, `fd2bsl` | Yes | Yes after the shared CCP13 libraries are built; the new reference-build script builds both | Functional Python ports; strict golden-output parity is still being validated |
| `fit` | `lfit` | No true headless version; uses PGPLOT/X11 | Partial; requires shared libraries, PGPLOT, X11, curses, and terminal libraries | Not in current scope |
| `ftorec` | `ftorec` | Yes | Yes after the shared CCP13 libraries are built; included in the new reference build | Functional Python port; strict FTOREC numerical parity remains open |
| `guifix` | `guifix` | No; uses PGPLOT/X11 | Partial; requires shared libraries, PGPLOT, X11, and terminal libraries | Not in current scope |
| `lsqint` | `lsqint_aug02` (installed as reference binary `lsqint`) | Yes | Yes after the shared CCP13 libraries are built; included in the new reference build | Functional supplied-reflection workflow; automatic DRAGON/space-group generation and full parity remain open |
| `sample` | `sample` | Yes | Yes after the shared CCP13 libraries are built | Not in current scope |
| `xconv` | `xconv` | No; Motif on Unix or MFC on Windows | Partial; Motif is required for the Unix build and the Windows project is obsolete | Not in current scope |
| `xfit` | `xfit` | No; Motif frontend to `lfit` | Partial; requires Motif to build and `lfit` at runtime | Not in current scope |
| `xfix` | `xfix` | No; Motif frontend to `guifix` | Partial; requires Motif to build and `guifix` at runtime | Not in current scope |

### Shared libraries

`software/libs` builds the BSL I/O, general I/O, numerical, FITPACK, and OTOKO
archives used by FTOREC, LSQINT, FDSCALE, FD2BSL, and several other programs.
The out-of-tree reference build compiles the required libraries before building
the four applications currently targeted by this Python package.
