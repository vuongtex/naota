"""The owner's create-experiment route keeps the compose budget the policy reserves.

A successful call writes the experiment definition and nothing else: no native work, no agent
call and no trial.
"""

from _paths import ROOT, SERVER  # noqa: F401

import contextlib
import json
import unittest

import fastapi
import httpx

import improvement_experiment_api as experiment_api
import improvement_experiment_service
import improvement_trial_service
import test_improvement_comparison_plans as plans_fixture

CREATE_ROUTE = '/improvement-experiments'
UNTOUCHED_TABLES = ('agent_calls', 'improvement_trials')
NEVER_WRITTEN = ('improvement_compose_authorizations', 'improvement_operations')
RESERVED_POLICY = {'id': 'paired-skill-v1', 'version': 1, 'multiple_tests': 3}
EXPERIMENTS_TABLE = "SELECT 1 FROM sqlite_master WHERE name='improvement_experiments'"
STORED_DEFINITION = 'SELECT definition_json FROM improvement_experiments'


class ComposedApiTests(unittest.IsolatedAsyncioTestCase):
    def plan_fixture(self):
        fixture = plans_fixture.ComparisonPlanTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def client_for(self, plans):
        """An HTTP client for an app whose experiment routes run on the fixture's real store."""
        trials = improvement_trial_service.OwnerTrialService(plans.host)
        experiments = improvement_experiment_service.ExperimentService(plans.plans(), trials)
        self.addAsyncCleanup(trials.close)
        self.addAsyncCleanup(experiments.close)
        app = fastapi.FastAPI()
        experiment_api.register(
            app,
            experiment_api.ExperimentApiDeps(
                read_store=lambda: plans.assets,
                resolve_brain=lambda brain: plans.owner.brain_id,
                owner_session=lambda request: None,
                service=lambda: experiments,
            ),
        )
        transport = httpx.ASGITransport(app=app)
        return httpx.AsyncClient(transport=transport, base_url='http://test')

    def first_row(self, plans, sql):
        with contextlib.closing(plans.store._conn()) as db:
            return db.execute(sql).fetchone()

    def untouched_counts(self, plans):
        return tuple(plans.count(table) for table in UNTOUCHED_TABLES)

    async def test_create_over_http_reserves_three_tests_and_refuses_a_budget_field(self):
        plans = self.plan_fixture()
        client = self.client_for(plans)
        body = dict(
            plans.request(candidate_policy='two_proposals_and_one_compose'),
            event_key='owner-http-reserved-composed-policy',
        )
        counts_before = self.untouched_counts(plans)

        async with client:
            # multiple_tests belongs to the policy, so a caller who sends it is refused.
            refused = await client.post(CREATE_ROUTE, json=dict(body, multiple_tests=3))
            self.assertEqual(refused.status_code, 400)
            self.assertIsNone(
                self.first_row(plans, EXPERIMENTS_TABLE),
                'a refused request still migrated the fixture schema',
            )
            created = await client.post(CREATE_ROUTE, json=body)
            self.assertEqual(created.status_code, 200, created.text)
            self.assertTrue(created.json()['ok'])

        definition = json.loads(self.first_row(plans, STORED_DEFINITION)[0])
        self.assertEqual(definition['decision_policy'], RESERVED_POLICY)
        self.assertEqual(self.untouched_counts(plans), counts_before)
        for table in NEVER_WRITTEN:
            self.assertEqual(plans.count(table), 0)


if __name__ == '__main__':
    unittest.main()
