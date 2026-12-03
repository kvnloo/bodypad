'use strict'
// Main-world hook: makes a bodypad pad appear in navigator.getGamepads() as a standard-mapped
// controller. xbox-xcloud-player (inside Greenlight) reads that API, so no player code changes.
//
// `bootstrap` is stringified and run in the page's main world by the preload
// (webFrame.executeJavaScript), so it must be self-contained: no closure over module scope.

function bootstrap() {
    const STALE_MS = 250
    // bodypad button bit (PlayStation names, chiaki-ng bit order) -> W3C "standard" button index
    const BIT_TO_STANDARD = {
        0: 0, // cross    -> A
        1: 1, // circle   -> B
        2: 2, // square   -> X
        3: 3, // triangle -> Y
        4: 14, // dpad left
        5: 15, // dpad right
        6: 12, // dpad up
        7: 13, // dpad down
        8: 4, // l1 -> LB
        9: 5, // r1 -> RB
        10: 10, // l3
        11: 11, // r3
        12: 9, // options -> Menu
        13: 8, // share -> View
        15: 16, // ps -> Nexus
    }
    const buttons = Array.from({ length: 17 }, () => ({ pressed: false, touched: false, value: 0 }))
    const axes = [0, 0, 0, 0]
    const pad = {
        id: 'bodypad virtual pad (STANDARD GAMEPAD)',
        index: 0,
        connected: true,
        mapping: 'standard',
        timestamp: 0,
        buttons,
        axes,
        vibrationActuator: null,
    }
    const realGetGamepads = navigator.getGamepads.bind(navigator)
    let active = false
    let lastPacket = 0

    function setButton(i, value) {
        buttons[i].value = value
        buttons[i].pressed = value > 0.5
        buttons[i].touched = value > 0
    }

    function idle() {
        for (let i = 0; i < buttons.length; i++) setButton(i, 0)
        axes[0] = axes[1] = axes[2] = axes[3] = 0
    }

    // state = [buttons, lx, ly, rx, ry, l2, r2]
    function set(state) {
        const [mask, lx, ly, rx, ry, l2, r2] = state
        for (const bit in BIT_TO_STANDARD) setButton(BIT_TO_STANDARD[bit], (mask >>> bit) & 1)
        setButton(6, l2 / 255)
        setButton(7, r2 / 255)
        axes[0] = lx / 32767
        axes[1] = ly / 32767
        axes[2] = rx / 32767
        axes[3] = ry / 32767
        pad.timestamp = performance.now()
        lastPacket = pad.timestamp
        if (!active) {
            active = true
            const ev = new Event('gamepadconnected')
            ev.gamepad = pad
            window.dispatchEvent(ev)
        }
    }

    // A dead tracker must not leave a stick held.
    setInterval(() => {
        if (active && performance.now() - lastPacket > STALE_MS) idle()
    }, STALE_MS / 2)

    navigator.getGamepads = function () {
        const real = Array.from(realGetGamepads())
        if (!active) return real
        let slot = real.findIndex((g) => g === null)
        if (slot < 0) slot = real.length
        pad.index = slot
        real[slot] = pad
        return real
    }

    window.__bodypad = { set, pad }
}

module.exports = { bootstrap }
