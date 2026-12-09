import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workers"))

from mongo_records import record_writer


class RecordWriterTests(unittest.IsolatedAsyncioTestCase):
    async def test_cloud_skips_mongodb(self):
        with patch("mongo_records.AsyncMongoClient") as client:
            async with record_writer("cloud", "CustomerTracing") as writer:
                self.assertIsNone(writer)
            client.assert_not_called()

    async def test_retry_targets_same_document_and_failure_reaches_worker(self):
        job = SimpleNamespace(
            process_instance_key="123",
            process_definition_id="customer-tracing-marketplace",
            variables=MagicMock(),
        )
        job.variables.to_dict.return_value = {"reportID": "R-1"}
        result = {"affectedOrders": []}
        callback = AsyncMock(return_value=result)
        with patch.dict("os.environ", MONGODB_URI="mongodb://localhost"), patch(
            "mongo_records.AsyncMongoClient"
        ) as client:
            mongo = client.return_value.__aenter__.return_value
            collection = mongo["DaESD"]["CustomerTracing"]
            collection.update_one = AsyncMock(side_effect=[RuntimeError("offline"), None])
            async with record_writer("local", "CustomerTracing") as writer:
                handler = writer(callback)
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    await handler(job)
                self.assertEqual(await handler(job), result)

            first, second = collection.update_one.await_args_list
            self.assertEqual(first, second)
            collection.update_one.assert_awaited_with(
                {"_id": "123"},
                {"$set": {**result, "reportID": "R-1", "processDefinitionId": job.process_definition_id}},
                upsert=True,
            )
