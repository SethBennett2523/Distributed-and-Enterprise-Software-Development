"""Save local worker results before Camunda completes each job."""

import os
from contextlib import asynccontextmanager

from pymongo import AsyncMongoClient


@asynccontextmanager
async def record_writer(profile, collection_name):
    if profile != "local":
        yield None
        return

    async with AsyncMongoClient(os.environ["MONGODB_URI"], timeoutMS=5000) as mongo:
        collection = mongo["DaESD"][collection_name]

        def wrap(callback):
            async def save_result(job):
                result = await callback(job)
                variables = job.variables.to_dict()
                fields = {
                    name: variables[name]
                    for name in (
                        "reportID", "productID", "affectedProductID", "incidentDescription",
                        "customerAction", "customerID", "responseText",
                    )
                    if name in variables
                }
                fields.update(result)
                fields["processDefinitionId"] = job.process_definition_id
                await collection.update_one(
                    {"_id": str(job.process_instance_key)}, {"$set": fields}, upsert=True
                )
                return result

            return save_result

        yield wrap
