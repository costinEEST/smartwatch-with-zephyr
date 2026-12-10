# Embedded / Zephyr glossary for a JavaScript developer

Each entry gives a JS comparison first, then the precise meaning.

## Tooling

| Term | JS comparison | What it really is |
|---|---|---|
| **Zephyr RTOS** | Node.js runtime + its standard library | A small real-time operating system compiled *together with* your app into one binary. There is no separate OS on the chip. |
| **west** | `npm` + `npx` | Zephyr's meta-tool: `west init` and `west update` fetch repos (like `npm install`), `west build` compiles, `west flash` uploads to the board. |
| **west manifest (`west.yml`)** | `package.json` + lockfile | Lists every Git repo (module) and the exact revision the workspace needs. |
| **module** (e.g. `hal_espressif`, `lvgl`) | an npm package | An external repo pulled in by west, such as vendor drivers or libraries. |
| **Zephyr SDK / toolchain** | the TypeScript compiler | A cross-compiler (`xtensa-espressif_esp32s3_zephyr-elf-gcc`) that runs on the Mac but produces machine code for the ESP32-S3 CPU. |
| **CMake + Ninja** | webpack/Vite config + the bundler engine | CMake generates the build plan, and Ninja runs it quickly. |
| **binary blobs** | a closed-source npm dependency | Precompiled Espressif Wi-Fi/BLE radio libraries. Fetch them with `west blobs fetch hal_espressif`. |
| **flashing** | deploying | Writing the compiled firmware into the chip's flash memory over USB. |
| **serial console / UART** | browser DevTools console | A text channel over USB. `printk()` and `LOG_INF()` output appears here, and so does the Zephyr shell (`hacktor:~$`). |

## Configuration

| Term | JS comparison | What it really is |
|---|---|---|
| **Kconfig / `prj.conf`** | feature flags or `.env` evaluated at build time | `CONFIG_LVGL=y` compiles the feature in. Anything not enabled is left out of the binary completely, which keeps the firmware small. |
| **Devicetree (`.dts`, `.overlay`)** | a JSON description of the hardware | Describes which chips exist, which bus they are on, and which pins they use. The C code asks for "the display" and doesn't hard-code pin numbers. |
| **overlay (`app.overlay`)** | spreading props over defaults: `{...board, ...mine}` | Your changes on top of the board's default devicetree. |
| **`compatible = "..."`** | matching an interface name to an implementation | Tells Zephyr which driver handles a node, e.g. `"galaxycore,gc9x01x"` selects the display driver. |
| **`chosen { zephyr,display = &gc9a01; }`** | dependency injection | Picks which device is "the" display or console for generic code. |
| **binding (`dts/bindings/*.yaml`)** | a TypeScript interface | Defines which properties a devicetree node is allowed or required to have. |

## Runtime

| Term | JS comparison | What it really is |
|---|---|---|
| **`main()`** | the entry script | Runs once in the main thread. Unlike a Node script, returning from it doesn't stop the device. |
| **thread** | a Web Worker with shared memory | Zephyr runs several threads with priorities, and the scheduler can preempt them. There is no single event loop. |
| **stack size (`CONFIG_MAIN_STACK_SIZE`)** | the max call-stack depth, but fixed in bytes | Each thread gets a fixed memory budget. Overflowing it crashes the device instead of throwing a `RangeError`. |
| **`k_sleep(K_MSEC(100))`** | `await sleep(100)` | Blocks *this* thread, and other threads keep running. |
| **work queue (`k_work`)** | `queueMicrotask` / `setTimeout(fn, 0)` | Defers a job to run later on a worker thread. |
| **timer (`k_timer`)** | `setInterval` | Runs a callback periodically. Keep the callback short. |
| **interrupt (ISR)** | an event listener that can fire *in the middle of any line of code* | Hardware signals the CPU directly. ISRs must be tiny and must never sleep. Pass the work on to a thread or work queue. |
| **mutex / semaphore** | a lock around shared state | Needed because threads really run concurrently. JS's single thread spares you from this. |
| **`malloc` / heap** | `new` objects | C has no garbage collector. Embedded code prefers memory allocated up front (static). |
| **pointer (`*`, `&`)** | a reference to an object | `&x` is the address of x, and `*p` is the value at that address. |
| **`struct`** | an object with a fixed shape | Like a TS interface instance with a fixed memory layout. |
| **`#define`, `#include`** | build-time `const` / `import` | Handled by the preprocessor before compiling, as text substitution. |

## Hardware and a little physics

| Term | Plain explanation |
|---|---|
| **GPIO** | A General-Purpose Input/Output pin. As an output, the chip sets it to 3.3 V (1) or 0 V (0). As an input, it reads which of those it sees. |
| **active-low** | "On" means 0 V. Reset and interrupt lines often work this way, and the devicetree flag `GPIO_ACTIVE_LOW` hides the inversion from your code. |
| **pull-up resistor** | A weak resistor connecting a line to 3.3 V, so the line reads 1 when nothing is pulling it to 0. Without one, the pin "floats" and reads random values. |
| **I2C** | A 2-wire bus (SDA = data, SCL = clock) shared by many chips, where each chip has an **address**. On the watch: touch `0x15`, fuel gauge `0x36`, IMU `0x6a`. Like several HTTP servers on one network, each with an IP address. |
| **SPI** | A faster 4-wire bus (clock, MOSI, MISO, chip-select), used for the display because it sends a lot of pixels. |
| **I2S** | A serial bus for digital audio (speaker amp, microphone). |
| **PWM** | Switching a pin on and off very fast. The on/off ratio controls the average power, for example backlight brightness. |
| **IMU** | Inertial Measurement Unit: an accelerometer (measures acceleration, including gravity, so it knows "down") and a gyroscope (measures rotation speed). Used for gestures and step counting. |
| **haptic driver (DRV2605)** | A chip that drives the vibration motor with preset effects (click, buzz) chosen by number. |
| **fuel gauge (MAX17048)** | Estimates battery percentage from the voltage. |
| **RGB565** | 16-bit color: 5 bits red, 6 green, 5 blue. A 240×240 frame is 240×240×2 = 115 KB. |
| **PSRAM** | Extra external RAM (8 MB) beside the chip's 512 KB internal SRAM. It is slower, but it fits large buffers. |
| **BLE GATT** | Bluetooth Low Energy's data model: a device exposes *services* that contain *characteristics*, which you can read, write, or subscribe to. Similar to a tiny REST API with websocket-style notifications. |
