# Offline copies of ocw.cs.pub.ro pages

The course site (`ocw.cs.pub.ro`) blocks automated readers with a bot check (Anubis), and the
workshop room may have weak Wi-Fi. So each page also has a copy here, saved by hand from Firefox.

## Mapping rule

Local path = this folder + whatever follows `/courses/` in the URL, plus `.html`:

```
https://ocw.cs.pub.ro/courses/si/laboratoare/2026/03
        → references/ocw/si/laboratoare/2026/03.html   (original page as saved, with images)
        → references/ocw/si/laboratoare/2026/03.md     (text copy, made by scripts/ocw2md.py)
        → references/ocw/si/laboratoare/2026/03.assets/ (the page's images, taken out of the .html by ocw2md.py)
```

**For the AI:** read the `.md`, which is small. Open the `.html` only if something seems lost in the
conversion. The `.md` shows the page's pictures from `NN.assets/`; open an image file there when a
diagram matters. If a file is missing, try the online URL. If you get "Access
Denied / Anubis", ask the user to save the page (steps below).

## How to save a page (user)

1. Open the online URL in Firefox and **scroll to the bottom** first: some pictures load only when they
   come into view, and SingleFile saves an empty placeholder for any that haven't loaded yet.
   Then save it with the **SingleFile** extension. That gives one `.html`
   file with images inlined. "Save Page As → Web Page, complete" also works, but it creates an extra `_files` folder.
2. Rename the file to the last part of the URL (`03.html`, `tema1.html`, ...) and move it to the local path below.
3. From the skill folder, run the command below. It converts every new page to `.md`, extracts its images to `NN.assets/`, lists pages still missing,
   and prints `remote image (not in the saved page)` for any picture that wasn't captured. Open the reported
   URL in Firefox and save the picture as `NN.assets/manual/<file name from the URL>`. The next conversion
   embeds it, and rebuilds never delete `manual/`. (The guide's `step10_notify.png` and `step11_quiz.png` were
   saved this way: two SingleFile saves missed them.) If it never loads, it's broken on the site:

```bash
python3 -I scripts/ocw2md.py --sync
```

## Pages

✅ = saved (as of 2026-12-10). Saved dates are recorded inside each `.md` header. Run `--sync` for the current saved/missing list.

### SI course (Sisteme Incorporate): https://ocw.cs.pub.ro/courses/si

| Title | Online | Local |
|---|---|---|
| ✅ **Hacktor Watch workshop** (the Saturday workshop, all 11 steps) | https://ocw.cs.pub.ro/courses/si/workshops/hacktor | `si/workshops/hacktor.html` |
| ✅ Lab 01: Zephyr RTOS, compilarea unei aplicații simple (**setup guide**) | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/01 | `si/laboratoare/2026/01.html` |
| ✅ Laborator 02. I2C – Haptics, Accelerometru, Giroscop | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/02 | `si/laboratoare/2026/02.html` |
| ✅ Laborator 03. Wi-Fi și Bluetooth Low Energy (BLE) | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/03 | `si/laboratoare/2026/03.html` |
| ✅ Laboratorul 04. MQTT | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/04 | `si/laboratoare/2026/04.html` |
| ✅ Laborator 05. LVGL – Interfețe grafice pe ceas | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/05 | `si/laboratoare/2026/05.html` |
| ✅ Laboratorul 06. QEMU & Tools | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/06 | `si/laboratoare/2026/06.html` |
| ✅ Laboratorul 07. The embedded boot process | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/07 | `si/laboratoare/2026/07.html` |
| ✅ Laboratorul 08. Root filesystem și servicii de sistem | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/08 | `si/laboratoare/2026/08.html` |
| ✅ Laboratorul 09. Kernel Build System | https://ocw.cs.pub.ro/courses/si/laboratoare/2026/09 | `si/laboratoare/2026/09.html` |
| Cursul 01. Intro · [slides](si/cursuri/slides/l01_2026.pdf) · [video](https://www.youtube.com/watch?v=LoeZsrgONUY) | https://ocw.cs.pub.ro/courses/si/cursuri/01 | `si/cursuri/01.html` |
| Cursul 02. Arhitectura Embedded · [slides](si/cursuri/slides/l02_2026.pdf) · [video](https://www.youtube.com/watch?v=RLOQxzbwnbE) | https://ocw.cs.pub.ro/courses/si/cursuri/02 | `si/cursuri/02.html` |
| Cursul 03. Consumul de energie in embedded (1) | https://ocw.cs.pub.ro/courses/si/cursuri/03 | `si/cursuri/03.html` |
| Cursul 04. Consumul de energie in embedded (2) | https://ocw.cs.pub.ro/courses/si/cursuri/04 | `si/cursuri/04.html` |
| Cursul 05. Software Power Management (1) | https://ocw.cs.pub.ro/courses/si/cursuri/05 | `si/cursuri/05.html` |
| Cursul 06. Software Power Management (2) | https://ocw.cs.pub.ro/courses/si/cursuri/06 | `si/cursuri/06.html` |
| Cursul 07. Sisteme de control (1) | https://ocw.cs.pub.ro/courses/si/cursuri/07 | `si/cursuri/07.html` |
| Cursul 08. Sisteme de control cu logică fuzzy | https://ocw.cs.pub.ro/courses/si/cursuri/08 | `si/cursuri/08.html` |
| Cursul 09. Software de timp real | https://ocw.cs.pub.ro/courses/si/cursuri/09 | `si/cursuri/09.html` |
| Cursul 10. Sisteme Reconfigurabile | https://ocw.cs.pub.ro/courses/si/cursuri/10 | `si/cursuri/10.html` |
| Cursul 11. Energy Harvesting | https://ocw.cs.pub.ro/courses/si/cursuri/11 | `si/cursuri/11.html` |
| Cursul 12. Internet of Things | https://ocw.cs.pub.ro/courses/si/cursuri/12 | `si/cursuri/12.html` |

Course **slides PDFs and YouTube recordings**: `si/cursuri/slides/` (PDFs) with `si/cursuri/slides/LINKS.md` (all links, ✅/⬜ status), generated by `scripts/cursuri_links.py` from the saved course pages.

Optional, from the other sidebar sections:

| Title | Online | Local |
|---|---|---|
| Tema de casă 1: Hacktor Watch 3.0 (wearable architecture) | https://ocw.cs.pub.ro/courses/si/2026/tema1 | `si/2026/tema1.html` |
| Desfășurătorul semestrului | https://ocw.cs.pub.ro/courses/si/administrativ/desfasurator | `si/administrativ/desfasurator.html` |
| Regulament | https://ocw.cs.pub.ro/courses/si/administrativ/regulament | `si/administrativ/regulament.html` |
| Yocto extended content | https://ocw.cs.pub.ro/courses/si/res/yocto-tutorial | `si/res/yocto-tutorial.html` |
| Arhiva: Laboratorul 11. Servicii IoT (2023) | https://ocw.cs.pub.ro/courses/si/arh2023/1 | `si/arh2023/1.html` |
| Arhiva: Laboratorul 11. CoAP & MQTT (2023) | https://ocw.cs.pub.ro/courses/si/arh2023/2 | `si/arh2023/2.html` |

### IoT course

| Title | Online | Local |
|---|---|---|
| Lab 11. Zephyr RTOS: Intro, building a simple app | https://ocw.cs.pub.ro/courses/iothings/laboratoare/2025/lab11 | `iothings/laboratoare/2025/lab11.html` |

Most relevant for the workshop: **hacktor**, then lab **01** (setup), **05** (LVGL), **02** (I2C, haptics, IMU), **03** (BLE/Wi-Fi), **04** (MQTT), and course **09** (real-time software).
Labs 06–09 are about embedded Linux (QEMU, boot, rootfs, kernel, Yocto), not Zephyr. Save them only for completeness.
