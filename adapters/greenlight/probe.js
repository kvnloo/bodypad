'use strict'
// UDP probe built on the same parser the Greenlight preload uses. Same contract as the C probe:
// node probe.js <port> <count>  ->  "ready", then `seq buttons lx ly rx ry l2 r2 latency_ns` per packet.
const dgram = require('dgram')
const { parse } = require('./bodypad-wire')

const [port, count] = [Number(process.argv[2]), Number(process.argv[3])]
const sock = dgram.createSocket('udp4')
const lines = []
let idle

function finish() {
    clearTimeout(idle)
    process.stdout.write(lines.join('\n') + (lines.length ? '\n' : ''), () => process.exit(0))
}
function arm() {
    clearTimeout(idle)
    idle = setTimeout(finish, 2000)
}

sock.on('message', (msg) => {
    const now = process.hrtime.bigint()
    const p = parse(msg)
    if (p === null) return
    lines.push(`${p.seq} ${p.buttons} ${p.lx} ${p.ly} ${p.rx} ${p.ry} ${p.l2} ${p.r2} ${now - p.tCaptureNs}`)
    if (lines.length >= count) finish()
    else arm()
})
sock.bind(port, '127.0.0.1', () => {
    console.log('ready')
    arm()
})
