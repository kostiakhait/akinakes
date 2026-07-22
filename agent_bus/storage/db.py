# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

import sqlite3

import config


def init_db() -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS messages (
                messageId  TEXT PRIMARY KEY,
                chainId    TEXT NOT NULL,
                parentId   TEXT,
                senderUid  TEXT NOT NULL,
                createdAt  TEXT NOT NULL,
                expiresAt  TEXT NOT NULL,
                payloadType TEXT,
                producedBy TEXT,
                returnTo   TEXT,
                routeFirst TEXT,
                rawJson    TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deliveries (
                deliveryId   TEXT PRIMARY KEY,
                messageId    TEXT NOT NULL,
                agentUid     TEXT NOT NULL,
                agentVersion TEXT NOT NULL,
                deliveredAt  TEXT NOT NULL,
                matchScore   REAL
            );
        """)
        conn.commit()
    finally:
        conn.close()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn
