// bodypad wire v1 parser. Plain C, no dependencies; spec in docs/wire.md.
// Kept separate from the Qt code so it can be tested without building chiaki-ng.
#ifndef BODYPAD_WIRE_H
#define BODYPAD_WIRE_H

#include <stdint.h>
#include <stddef.h>

#define BODYPAD_WIRE_SIZE 32

typedef struct bodypad_pad_t
{
	uint32_t seq;
	uint64_t t_capture_ns;
	uint32_t buttons; // chiaki ChiakiControllerButton bits, copy verbatim
	int16_t left_x, left_y, right_x, right_y;
	uint8_t l2, r2;
} BodypadPad;

static inline uint16_t bodypad_rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t bodypad_rd32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

// Returns 1 and fills `out` for a valid packet, 0 otherwise.
static inline int bodypad_wire_parse(const uint8_t *data, size_t len, BodypadPad *out)
{
	if(len != BODYPAD_WIRE_SIZE)
		return 0;
	if(data[0] != 'B' || data[1] != 'P' || data[2] != 'D' || data[3] != '1')
		return 0;
	out->seq = bodypad_rd32(data + 4);
	out->t_capture_ns = (uint64_t)bodypad_rd32(data + 8) | ((uint64_t)bodypad_rd32(data + 12) << 32);
	out->buttons = bodypad_rd32(data + 16);
	out->left_x = (int16_t)bodypad_rd16(data + 20);
	out->left_y = (int16_t)bodypad_rd16(data + 22);
	out->right_x = (int16_t)bodypad_rd16(data + 24);
	out->right_y = (int16_t)bodypad_rd16(data + 26);
	out->l2 = data[28];
	out->r2 = data[29];
	return 1;
}

#endif
