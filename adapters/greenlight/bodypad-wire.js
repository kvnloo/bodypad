'use strict'
// bodypad wire v1 parser (docs/wire.md). Plain CommonJS, Node Buffer only.

const WIRE_SIZE = 32

/** @returns {{seq:number,tCaptureNs:bigint,buttons:number,lx:number,ly:number,rx:number,ry:number,l2:number,r2:number}|null} */
function parse(buf) {
    if (buf.length !== WIRE_SIZE || buf.toString('latin1', 0, 4) !== 'BPD1') return null
    return {
        seq: buf.readUInt32LE(4),
        tCaptureNs: buf.readBigUInt64LE(8),
        buttons: buf.readUInt32LE(16),
        lx: buf.readInt16LE(20),
        ly: buf.readInt16LE(22),
        rx: buf.readInt16LE(24),
        ry: buf.readInt16LE(26),
        l2: buf.readUInt8(28),
        r2: buf.readUInt8(29),
    }
}

module.exports = { WIRE_SIZE, parse }
