import asyncio

from contextlib import asynccontextmanager

from src import settings


class InferenceOverloaded(Exception):
    pass


class InferenceAdmission:

    def __init__(self, capacity, timeout_seconds):

        if capacity < 1:
            raise ValueError("Invalid admission capacity")

        if timeout_seconds <= 0:
            raise ValueError("Invalid admission timeout")

        self.capacity = capacity
        self.timeout_seconds = timeout_seconds
        self._semaphore = asyncio.Semaphore(capacity)

    @asynccontextmanager
    async def slot(self):

        try:

            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=self.timeout_seconds
            )

        except asyncio.TimeoutError as exc:

            raise InferenceOverloaded(
                "Inference capacity exhausted"
            ) from exc

        try:

            yield

        finally:

            self._semaphore.release()


admission = InferenceAdmission(
    capacity=settings.MAX_CONCURRENT_INFERENCES,
    timeout_seconds=settings.INFERENCE_QUEUE_TIMEOUT
)
