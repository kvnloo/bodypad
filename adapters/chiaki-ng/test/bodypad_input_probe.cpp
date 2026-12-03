// SPDX-License-Identifier: LicenseRef-AGPL-3.0-only-OpenSSL (same as chiaki-ng; see adapters/chiaki-ng/LICENSES)
// Runs the real BodypadInput (compiled from the patched chiaki-ng tree) in a bare Qt event loop.
// usage: probe <port> <count>   -> "ready", then per StateChanged: `buttons lx ly rx ry l2 r2`, then `idle` once the 250 ms silence timeout idles the pad.
#include <bodypadinput.h>

#include <QCoreApplication>
#include <QHostAddress>
#include <QTimer>
#include <cstdio>

int main(int argc, char **argv)
{
	QCoreApplication app(argc, argv);
	if(argc < 3)
		return 2;
	const quint16 port = QString(argv[1]).toUShort();
	const int count = QString(argv[2]).toInt();
	ChiakiControllerState state;
	BodypadInput input(QHostAddress(QHostAddress::LocalHost), port, &state);
	if(!input.IsListening())
		return 3;
	// One StateChanged per received datagram batch; after `count` of them, the next one is the 250 ms idle.
	int seen = 0;
	bool idle_reported = false;
	QObject::connect(&input, &BodypadInput::StateChanged, [&]() {
		if(seen >= count)
		{
			const bool idle = state.buttons == 0 && state.left_x == 0 && state.left_y == 0 && state.right_x == 0
				&& state.right_y == 0 && state.l2_state == 0 && state.r2_state == 0;
			std::printf(idle ? "idle\n" : "not-idle\n");
			std::fflush(stdout);
			idle_reported = idle;
			app.quit();
			return;
		}
		seen++;
		std::printf("%u %d %d %d %d %u %u\n", state.buttons, state.left_x, state.left_y, state.right_x, state.right_y,
			state.l2_state, state.r2_state);
		std::fflush(stdout);
	});
	std::printf("ready\n");
	std::fflush(stdout);
	QTimer::singleShot(15000, &app, &QCoreApplication::quit);
	return app.exec() == 0 && idle_reported ? 0 : 4;
}
