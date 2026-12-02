# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

import socket


class GqrxCtrl:
    """Control a Gqrx receiver through its TCP remote-control protocol."""

    def __init__(self, gqrxHostIp: str, debugOn: bool) -> None:
        self.ip = gqrxHostIp
        self.port = 7356
        self.bufSize = 1024
        self.debugOn = debugOn

        # Establish TCP connection to GQRX
        self.qgrxClient = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # self.qgrxClient.connect((self.ip, self.port))

    def gqrxTuneFreq(self, freq: int) -> None:
        message = "F " + str(freq)
        if self.debugOn:
            print(message)
        # self.qgrxClient.send(message)

    def gqrxSetDemodMode(self, DemodMode: str) -> None:
        message = "M " + DemodMode
        if self.debugOn:
            print(message)
            # self.qgrxClient.send(message)

    def gqrxClose(self):
        self.gqrxClient.close()
