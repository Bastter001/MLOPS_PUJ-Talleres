import asyncio
import unittest

from src.concurrency import (
    InferenceAdmission,
    InferenceOverloaded
)


class AdmissionTests(unittest.IsolatedAsyncioTestCase):

    async def test_capacity(self):

        controller = InferenceAdmission(2, 0.05)

        async with controller.slot():

            async with controller.slot():

                with self.assertRaises(InferenceOverloaded):

                    async with controller.slot():
                        self.fail("Capacity exceeded")

    async def test_release_after_error(self):

        controller = InferenceAdmission(1, 0.05)

        with self.assertRaises(ValueError):

            async with controller.slot():
                raise ValueError("Synthetic error")

        async with controller.slot():
            self.assertTrue(True)

    async def test_waiting_request(self):

        controller = InferenceAdmission(1, 1)

        entered = asyncio.Event()
        released = asyncio.Event()

        async def holder():

            async with controller.slot():
                entered.set()
                await asyncio.sleep(0.05)

            released.set()

        task = asyncio.create_task(holder())

        await entered.wait()

        async with controller.slot():
            self.assertTrue(released.is_set())

        await task

    async def test_concurrent_limit(self):

        controller = InferenceAdmission(4, 2)

        active = 0
        peak = 0

        async def worker():

            nonlocal active, peak

            async with controller.slot():

                active += 1
                peak = max(peak, active)

                try:
                    await asyncio.sleep(0.02)
                finally:
                    active -= 1

        await asyncio.gather(
            *[worker() for _ in range(20)]
        )

        self.assertEqual(peak, 4)
        self.assertEqual(active, 0)


if __name__ == "__main__":
    unittest.main()
