"""Optional coarse-grained Temporal adapter. Not yet validated with a live server."""
import asyncio, os, concurrent.futures
from datetime import timedelta
from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.worker import Worker
from temporalio.common import RetryPolicy

@activity.defn(name="run_local_fixture")
def run_local_fixture(scenario: str):
    from oncall.workflow import execute
    from oncall.runner import ROOT
    if scenario not in {"repair","bad-patch","rollback","low-traffic","latency"}: raise ValueError("unknown scenario")
    incident,_=execute(ROOT/"runs",bad_patch=scenario=="bad-patch",postdeploy_fault=scenario=="rollback",insufficient_traffic=scenario=="low-traffic",latency_fault=scenario=="latency")
    return {"id":incident["id"],"status":incident["status"]}

@workflow.defn(name="AegisLocalFixture")
class LocalFixtureWorkflow:
    @workflow.run
    async def run(self,scenario:str):
        return await workflow.execute_activity("run_local_fixture",scenario,start_to_close_timeout=timedelta(minutes=3),retry_policy=RetryPolicy(maximum_attempts=1))

async def main():
    client=await Client.connect(os.getenv("AEGIS_TEMPORAL_ADDRESS","localhost:7233"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        worker=Worker(client,task_queue="aegis-local",workflows=[LocalFixtureWorkflow],activities=[run_local_fixture],activity_executor=executor,max_concurrent_activities=1)
        await worker.run()

if __name__=="__main__": asyncio.run(main())
