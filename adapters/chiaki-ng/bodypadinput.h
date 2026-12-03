// SPDX-License-Identifier: LicenseRef-AGPL-3.0-only-OpenSSL (same as chiaki-ng; see adapters/chiaki-ng/LICENSES)
#ifndef CHIAKI_BODYPADINPUT_H
#define CHIAKI_BODYPADINPUT_H

#include <chiaki/controller.h>

#include <QObject>
#include <QTimer>
#include <QUdpSocket>
#include <QElapsedTimer>

// Receives bodypad wire v1 datagrams (docs/wire.md in kvnloo/bodypad) and keeps
// `*target` equal to the newest pad state. If no packet arrives for
// STALE_MS the pad is idled, so a crashed tracker never leaves a stick held.
class BodypadInput : public QObject
{
	Q_OBJECT

public:
	static constexpr int STALE_MS = 250;

	BodypadInput(const QHostAddress &host, quint16 port, ChiakiControllerState *target, QObject *parent = nullptr);
	bool IsListening() const { return listening; }

signals:
	void StateChanged();

private slots:
	void ReadPending();
	void CheckStale();

private:
	QUdpSocket socket;
	ChiakiControllerState *target;
	QTimer stale_timer;
	QElapsedTimer since_packet;
	bool listening = false;
	bool held = false; // target currently holds a non-idle state
};

#endif
