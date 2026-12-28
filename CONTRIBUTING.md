# Development

Start with [the plan](PROJECT_PLAN.md) and [repository guidance](AGENTS.md). Use a dedicated test database, synthetic data and separate Redis DB. Run [the test sequence](docs/testing.md) before proposing a change.

Keep migrations explicit and commit the corresponding lockfile with dependency changes. For a service used by multiple transports, add a shared domain test and a boundary test for each role affected. Include failure and replay cases. Use Conventional Commits and describe migration risks in your pull request.

Review [source terms](NOTICE.md) before contributing. No rights to third-party project code should be assumed.
