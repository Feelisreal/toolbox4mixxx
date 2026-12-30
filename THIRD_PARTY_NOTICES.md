# Third-party notices

Toolbox4Mixxx is an independent community project. It is not affiliated with
Mixxx, AlphaTheta or Rekordbox.

## Project license

Toolbox4Mixxx is distributed under the GNU General Public License v3.0
(see `LICENSE`).

## Bundled language runtime

The Windows package includes a Python 3.12 runtime for running the local
backend and the native file dialogs.

- **Python** — Copyright © Python Software Foundation. Distributed under the
  PSF License Agreement v2. The full license text is included in the packaged
  runtime as `runtime/LICENSE.txt`.
- **Tcl/Tk** — Copyright © Regents of the University of California, Sun
  Microsystems, Inc., Scriptics Corporation, ActiveState Corporation and other
  parties. Tcl/Tk is distributed under a BSD-style license. The Tk license terms
  are included in the runtime under `runtime/tcl/tk8.6/license.terms`.

The Tcl license terms read as follows (source: <https://github.com/tcltk/tcl/blob/main/license.terms>):

```text
This software is copyrighted by the Regents of the University of
California, Sun Microsystems, Inc., Scriptics Corporation, ActiveState
Corporation and other parties.  The following terms apply to all files
associated with the software unless explicitly disclaimed in
individual files.

The authors hereby grant permission to use, copy, modify, distribute,
and license this software and its documentation for any purpose, provided
that existing copyright notices are retained in all copies and that this
notice is included verbatim in any distributions. No written agreement,
license, or royalty fee is required for any of the authorized uses.
Modifications to this software may be copyrighted by their authors
and need not follow the licensing terms described here, provided that
the new terms are clearly indicated on the first page of each file where
they apply.

IN NO EVENT SHALL THE AUTHORS OR DISTRIBUTORS BE LIABLE TO ANY PARTY
FOR DIRECT, INDIRECT, SPECIAL, INCIDENTAL, OR CONSEQUENTIAL DAMAGES
ARISING OUT OF THE USE OF THIS SOFTWARE, ITS DOCUMENTATION, OR ANY
DERIVATIVES THEREOF, EVEN IF THE AUTHORS HAVE BEEN ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.

THE AUTHORS AND DISTRIBUTORS SPECIFICALLY DISCLAIM ANY WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE, AND NON-INFRINGEMENT.  THIS SOFTWARE
IS PROVIDED ON AN "AS IS" BASIS, AND THE AUTHORS AND DISTRIBUTORS HAVE
NO OBLIGATION TO PROVIDE MAINTENANCE, SUPPORT, UPDATES, ENHANCEMENTS, OR
MODIFICATIONS.

GOVERNMENT USE: If you are acquiring this software on behalf of the
U.S. government, the Government shall have only "Restricted Rights"
in the software and related documentation as defined in the Federal
Acquisition Regulations (FARs) in Clause 52.227.19 (c) (2).  If you
are acquiring the software on behalf of the Department of Defense, the
software shall be classified as "Commercial Computer Software" and the
Government shall have only "Restricted Rights" as defined in Clause
252.227-7014 (b) (3) of DFARs.  Notwithstanding the foregoing, the
authors grant the U.S. Government and others acting in its behalf
permission to use and distribute the software in accordance with the
terms specified in this license.
```

## Icons and fonts

- The interface uses locally bundled fonts, so no external font server is
  contacted:
  - **Space Grotesk** — Copyright © 2020 The Space Grotesk Project Authors,
    SIL Open Font License 1.1. License text: `mixxx_studio/web/assets/fonts/OFL-SpaceGrotesk.txt`.
  - **IBM Plex Sans** — Copyright © 2017 IBM Corp., SIL Open Font License 1.1.
    License text: `mixxx_studio/web/assets/fonts/OFL-IBMPlexSans.txt`.
  - **JetBrains Mono** — Copyright © 2020 The JetBrains Mono Project Authors,
    SIL Open Font License 1.1. License text: `mixxx_studio/web/assets/fonts/OFL-JetBrainsMono.txt`.
- The geometric icon set, the brand mark and the generated app icons are
  original Toolbox4Mixxx artwork created for this project.
- Several inline SVG icon motifs are inspired by
  [Lucide](https://lucide.dev/) (ISC License, Copyright © Lucide Contributors).
  The rest of the icon set and the Toolbox4Mixxx logo were created for this
  project.

ISC License text for Lucide:

```text
Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

## Browser and platform

The Windows package does not include Microsoft Edge or Chromium. It uses the
Microsoft Edge installation provided by Windows to display the local web
interface in an app-style window. If Edge is not available, Toolbox4Mixxx falls
back to the user's default browser. The app never sends library data to a
network service.
