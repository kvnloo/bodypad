// SPDX-License-Identifier: LicenseRef-AGPL-3.0-only-OpenSSL (same as chiaki-ng; see adapters/chiaki-ng/LICENSES)
#include <bodypadinput.h>
#include "bodypad_wire.h"

#include <QDebug>

BodypadInput::BodypadInput(const QHostAddress &host, quint16 port, ChiakiControllerState *target, QObject *parent)
	: QObject(parent), target(target)
{
	chiaki_controller_state_set_idle(target);
	listening = socket.bind(host, port, QAbstractSocket::DontShareAddress);
	if(!listening)
		qWarning() << "bodypad: cannot listen on" << host.toString() << port << socket.errorString();
	else
		qInfo() << "bodypad: listening on" << host.toString() << port;
	connect(&socket, &QUdpSocket::readyRead, this, &BodypadInput::ReadPending);
	stale_timer.setInterval(STALE_MS / 2);
	connect(&stale_timer, &QTimer::timeout, this, &BodypadInput::CheckStale);
	stale_timer.start();
	since_packet.start();
}

void BodypadInput::ReadPending()
{
	bool changed = false;
	while(socket.hasPendingDatagrams())
	{
		QByteArray data;
		data.resize(socket.pendingDatagramSize());
		socket.readDatagram(data.data(), data.size());
		BodypadPad pad;
		if(!bodypad_wire_parse(reinterpret_cast<const uint8_t *>(data.constData()), static_cast<size_t>(data.size()), &pad))
			continue;
		// Keep touch/gyro fields untouched (idle); bodypad only drives buttons, sticks and triggers.
		target->buttons = pad.buttons;
		target->left_x = pad.left_x;
		target->left_y = pad.left_y;
		target->right_x = pad.right_x;
		target->right_y = pad.right_y;
		target->l2_state = pad.l2;
		target->r2_state = pad.r2;
		held = true;
		changed = true;
		since_packet.restart();
	}
	if(changed)
		emit StateChanged();
}

void BodypadInput::CheckStale()
{
	if(!held || since_packet.elapsed() < STALE_MS)
		return;
	chiaki_controller_state_set_idle(target);
	held = false;
	emit StateChanged();
}
