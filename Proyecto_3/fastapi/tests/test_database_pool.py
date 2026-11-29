import unittest

from unittest.mock import MagicMock, patch

from src import database


class DatabasePoolTests(unittest.TestCase):

    def test_connection_released(self):

        pool = MagicMock()
        conn = pool.getconn.return_value
        conn.closed = 0

        with patch.object(
            database, "get_pool", return_value=pool
        ):

            with database.connection() as result:
                self.assertIs(result, conn)

        conn.commit.assert_called_once()

        pool.putconn.assert_called_once_with(
            conn, close=False
        )

    def test_rollback_and_release(self):

        pool = MagicMock()
        conn = pool.getconn.return_value
        conn.closed = 0

        with patch.object(
            database, "get_pool", return_value=pool
        ):

            with self.assertRaises(ValueError):

                with database.connection():
                    raise ValueError("Synthetic error")

        conn.rollback.assert_called_once()

        pool.putconn.assert_called_once_with(
            conn, close=False
        )

    def test_failed_rollback_discards_connection(self):

        pool = MagicMock()
        conn = pool.getconn.return_value
        conn.closed = 0

        conn.rollback.side_effect = RuntimeError(
            "Rollback failed"
        )

        with patch.object(
            database, "get_pool", return_value=pool
        ):

            with self.assertRaises(ValueError):

                with database.connection():
                    raise ValueError("Transaction failed")

        pool.putconn.assert_called_once_with(
            conn, close=True
        )

    def test_pool_timeout(self):

        slots = MagicMock()
        slots.acquire.return_value = False

        with patch.object(
            database, "_pool_slots", slots
        ):

            with self.assertRaises(
                database.DatabasePoolTimeout
            ):

                with database.connection():
                    self.fail("Unexpected connection")

        slots.release.assert_not_called()

    def test_getconn_failure_releases_slot(self):

        pool = MagicMock()

        pool.getconn.side_effect = RuntimeError(
            "Connection acquisition failed"
        )

        slots = MagicMock()
        slots.acquire.return_value = True

        with patch.object(
            database, "_pool_slots", slots
        ):

            with patch.object(
                database, "get_pool", return_value=pool
            ):

                with self.assertRaises(RuntimeError):

                    with database.connection():
                        pass

        slots.release.assert_called_once()

    def test_putconn_failure_releases_slot(self):

        pool = MagicMock()
        conn = pool.getconn.return_value
        conn.closed = 0

        pool.putconn.side_effect = RuntimeError(
            "Connection return failed"
        )

        slots = MagicMock()
        slots.acquire.return_value = True

        with patch.object(
            database, "_pool_slots", slots
        ):

            with patch.object(
                database, "get_pool", return_value=pool
            ):

                with self.assertRaises(RuntimeError):

                    with database.connection():
                        pass

        slots.release.assert_called_once()


if __name__ == "__main__":
    unittest.main()
