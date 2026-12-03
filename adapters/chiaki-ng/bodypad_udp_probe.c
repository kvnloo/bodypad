// UDP probe built on the same parser the chiaki-ng adapter uses (bodypad_wire.h).
// usage: bodypad_udp_probe <port> <count>
// Prints "ready", then one line per valid packet: seq buttons lx ly rx ry l2 r2 latency_ns.
// Exits after <count> packets or 2 s of silence. Used by bodypad.bench to check that what the
// receiver decodes equals what the sender sent, and to time capture -> decoded.
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#include "bodypad_wire.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static uint64_t now_ns(void)
{
	struct timespec ts;
#ifdef __APPLE__
	clock_gettime(CLOCK_MONOTONIC_RAW, &ts); // matches Node's process.hrtime and bodypad's clock_ns() on macOS
#else
	clock_gettime(CLOCK_MONOTONIC, &ts);
#endif
	return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

int main(int argc, char **argv)
{
	if(argc != 3) { fprintf(stderr, "usage: %s port count\n", argv[0]); return 2; }
	int port = atoi(argv[1]);
	long want = atol(argv[2]);
	int fd = socket(AF_INET, SOCK_DGRAM, 0);
	struct sockaddr_in addr = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port) };
	addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	if(fd < 0 || bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) { perror("bind"); return 2; }
	puts("ready");
	fflush(stdout);
	long got = 0;
	while(got < want)
	{
		struct pollfd p = { .fd = fd, .events = POLLIN };
		if(poll(&p, 1, 2000) <= 0)
			break;
		uint8_t buf[256];
		ssize_t n = recv(fd, buf, sizeof(buf), 0);
		uint64_t t = now_ns();
		BodypadPad pad;
		if(n < 0 || !bodypad_wire_parse(buf, (size_t)n, &pad))
			continue;
		printf("%u %u %d %d %d %d %u %u %lld\n", pad.seq, pad.buttons, pad.left_x, pad.left_y, pad.right_x,
			pad.right_y, pad.l2, pad.r2, (long long)(t - pad.t_capture_ns));
		got++;
	}
	return 0;
}
