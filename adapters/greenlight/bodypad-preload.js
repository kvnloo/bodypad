'use strict'
// Loaded from Greenlight's Electron preload. BODYPAD_UDP_PORT=9944 enables it (off otherwise);
// BODYPAD_UDP_HOST defaults to 127.0.0.1. Listens for bodypad wire v1 and feeds the main-world hook.
const dgram = require('dgram')
const { webFrame } = require('electron')
const { parse } = require('./bodypad-wire')
const { bootstrap } = require('./bodypad-hook')

function start(env = process.env) {
    const port = Number(env.BODYPAD_UDP_PORT)
    if (!Number.isInteger(port) || port <= 0 || port > 65535) return null

    webFrame.executeJavaScript(`(${bootstrap.toString()})()`)

    const sock = dgram.createSocket('udp4')
    sock.on('message', (msg) => {
        const p = parse(msg)
        if (p === null) return
        webFrame.executeJavaScript(
            `window.__bodypad && window.__bodypad.set([${p.buttons},${p.lx},${p.ly},${p.rx},${p.ry},${p.l2},${p.r2}])`
        )
    })
    sock.on('error', (e) => console.warn('[bodypad] udp error', e.message))
    sock.bind(port, env.BODYPAD_UDP_HOST || '127.0.0.1', () => console.info('[bodypad] listening on', port))
    return sock
}

start()

module.exports = { start }
