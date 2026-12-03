'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const { bootstrap } = require('../bodypad-hook')
const { parse } = require('../bodypad-wire')

// Run bootstrap exactly as the preload does: stringified, in a scope with fake page globals.
function page(realPads = []) {
    const window = new EventTarget()
    const navigator = { getGamepads: () => realPads }
    let tick = null
    const setInterval = (fn) => { tick = fn }
    new Function('window', 'navigator', 'setInterval', `(${bootstrap.toString()})()`)(window, navigator, setInterval)
    const events = []
    window.addEventListener('gamepadconnected', (e) => events.push(e.gamepad))
    return { window, navigator, tick: () => tick(), events }
}

const A = 1 << 0, CIRCLE = 1 << 1, L1 = 1 << 8, DPAD_UP = 1 << 6, OPTIONS = 1 << 12, PS = 1 << 15

test('hidden until the first packet, then a standard pad appears and announces itself', () => {
    const p = page()
    assert.equal(p.navigator.getGamepads().filter(Boolean).length, 0)
    p.window.__bodypad.set([0, 0, 0, 0, 0, 0, 0])
    const pad = p.navigator.getGamepads()[0]
    assert.equal(pad.mapping, 'standard')
    assert.equal(pad.buttons.length, 17)
    assert.equal(p.events.length, 1)
    p.window.__bodypad.set([0, 0, 0, 0, 0, 0, 0])
    assert.equal(p.events.length, 1, 'announce once')
})

test('buttons land on the W3C standard indices xbox-xcloud-player reads', () => {
    const p = page()
    p.window.__bodypad.set([A | CIRCLE | L1 | DPAD_UP | OPTIONS | PS, 0, 0, 0, 0, 0, 0])
    const b = p.navigator.getGamepads()[0].buttons
    const pressed = b.map((x, i) => (x.pressed ? i : -1)).filter((i) => i >= 0)
    assert.deepEqual(pressed, [0, 1, 4, 9, 12, 16])
})

test('sticks keep sign (down positive) and triggers become analog values', () => {
    const p = page()
    p.window.__bodypad.set([0, -32767, 32767, 16384, 0, 255, 128])
    const pad = p.navigator.getGamepads()[0]
    assert.equal(pad.axes[0], -1)
    assert.equal(pad.axes[1], 1)
    assert.ok(Math.abs(pad.axes[2] - 0.5) < 1e-3)
    assert.equal(pad.buttons[6].value, 1)
    assert.ok(Math.abs(pad.buttons[7].value - 128 / 255) < 1e-9)
    assert.equal(pad.buttons[6].pressed, true)
})

test('takes the first free slot and keeps real controllers', () => {
    const real = { id: 'real', index: 0, buttons: [], axes: [] }
    const p = page([real, null])
    p.window.__bodypad.set([0, 0, 0, 0, 0, 0, 0])
    const pads = p.navigator.getGamepads()
    assert.equal(pads[0], real)
    assert.equal(pads[1].index, 1)
    assert.match(pads[1].id, /bodypad/)
})

test('a silent tracker idles the pad instead of leaving inputs held', () => {
    const p = page()
    p.window.__bodypad.set([A, 32767, 0, 0, 0, 255, 0])
    assert.equal(p.navigator.getGamepads()[0].buttons[0].pressed, true)
    // fake clock: pretend 300 ms passed
    const realNow = performance.now.bind(performance)
    performance.now = () => realNow() + 300
    try { p.tick() } finally { performance.now = realNow }
    const pad = p.navigator.getGamepads()[0]
    assert.equal(pad.buttons[0].pressed, false)
    assert.equal(pad.axes[0], 0)
    assert.equal(pad.buttons[6].value, 0)
})

test('wire parser reads the Python packet and rejects junk', () => {
    // pack(PadState(buttons=1|1024, lx=-32767, ly=5, rx=32767, ry=-1, l2=255, r2=7), seq=9, t=2**40+1)
    const hex = '42504431' + '09000000' + '0100000000010000' + '01040000' + '01800500ff7fffff' + 'ff070000'
    const p = parse(Buffer.from(hex, 'hex'))
    assert.deepEqual(
        [p.seq, p.tCaptureNs, p.buttons, p.lx, p.ly, p.rx, p.ry, p.l2, p.r2],
        [9, 2n ** 40n + 1n, 1025, -32767, 5, 32767, -1, 255, 7]
    )
    assert.equal(parse(Buffer.from('nope')), null)
    assert.equal(parse(Buffer.concat([Buffer.from('XXXX'), Buffer.alloc(28)])), null)
})
