// Loads Greenlight's BUILT preload (packages/desktop/app/preload.js) into a hidden BrowserWindow with
// Greenlight's own webPreferences, feeds it wire v1 over UDP, and asserts what navigator.getGamepads()
// shows. Hidden window and no dock icon: it never takes focus.
// usage: BODYPAD_UDP_PORT=9944 electron . <path to built preload.js>
const { app, BrowserWindow } = require('electron')
const assert = require('node:assert/strict')
const dgram = require('dgram')
const path = require('path')

if (app.dock) app.dock.hide()

const CROSS = 1 << 0, R1 = 1 << 9

function packet(seq, buttons, lx, ly, r2) {
    const b = Buffer.alloc(32)
    b.write('BPD1', 0)
    b.writeUInt32LE(seq, 4)
    b.writeBigUInt64LE(process.hrtime.bigint(), 8)
    b.writeUInt32LE(buttons, 16)
    b.writeInt16LE(lx, 20)
    b.writeInt16LE(ly, 22)
    b.writeUInt8(r2, 29)
    return b
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

app.whenReady().then(async () => {
    const win = new BrowserWindow({
        show: false,
        webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: false, preload: path.resolve(process.argv[2]) },
    })
    win.webContents.on('preload-error', (_e, p, err) => { console.error('PRELOAD-ERROR', p, err); app.exit(1) })
    await win.loadURL('data:text/html,<title>bodypad</title>')
    const pads = async () => JSON.parse(await win.webContents.executeJavaScript(
        `JSON.stringify({hook: typeof window.__bodypad, pads: Array.from(navigator.getGamepads()).filter(Boolean).map(g => ({
            id: g.id, mapping: g.mapping,
            pressed: g.buttons.map((b, i) => b.pressed ? i : -1).filter(i => i >= 0),
            r2: g.buttons[7].value, axes: g.axes}))})`))
    try {
        const before = await pads()
        console.log('before', JSON.stringify(before))
        assert.equal(before.hook, 'object', 'preload did not install window.__bodypad (not bundled or not run)')
        assert.equal(before.pads.length, 0, 'pad must stay hidden until the first packet')

        const sock = dgram.createSocket('udp4')
        const port = Number(process.env.BODYPAD_UDP_PORT)
        for (let i = 0; i < 5; i++) { sock.send(packet(i, CROSS | R1, 0, -20000, 200), port, '127.0.0.1'); await sleep(30) }
        await sleep(200)
        const after = await pads()
        console.log('after ', JSON.stringify(after))
        const [pad] = after.pads
        assert.equal(pad.mapping, 'standard')
        assert.deepEqual(pad.pressed, [0, 5, 7], 'cross->A(0), r1->RB(5), r2 value 200->button 7 pressed')
        assert.ok(Math.abs(pad.axes[1] - -20000 / 32767) < 1e-6, 'left stick forward')
        assert.ok(Math.abs(pad.r2 - 200 / 255) < 1e-6)

        await sleep(500) // > 250 ms of silence must idle the pad
        const idle = await pads()
        console.log('idle  ', JSON.stringify(idle))
        assert.deepEqual(idle.pads[0].pressed, [])
        assert.deepEqual(idle.pads[0].axes, [0, 0, 0, 0])
        console.log('OK')
        app.exit(0)
    } catch (e) {
        console.error('FAIL', e.message)
        app.exit(1)
    }
})
