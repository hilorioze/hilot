# Changelog

## [0.4.1](https://github.com/hilorioze/hilot/compare/v0.4.0...v0.4.1) (2026-12-26)


### Bug Fixes

* skip youtube channel links redirected to consent page ([fcb7695](https://github.com/hilorioze/hilot/commit/fcb7695dd3ed3199bd0fdd72130ae3292880dbea))

## [0.4.0](https://github.com/hilorioze/hilot/compare/v0.3.1...v0.4.0) (2026-12-23)


### Features

* log owner activity of sends ([141d2ab](https://github.com/hilorioze/hilot/commit/141d2ab58d3e9731aa23860af1b74cef8bb50c6a))
* support `aarch64-linux` ([c5c7106](https://github.com/hilorioze/hilot/commit/c5c71064ae9a4a2b23af1cf01780c7bf96c8479f))


### Bug Fixes

* allow concurrent deliveries to remove progress reaction ([ddb3ba2](https://github.com/hilorioze/hilot/commit/ddb3ba282e66c6dd5b52186dbe125527312bf971))
* finish concurrent retries of scheduled messages ([663354f](https://github.com/hilorioze/hilot/commit/663354fac182415e7b291c90d05bf7b9a954a79e))
* restart the detector once it loses its page ([b9dabf3](https://github.com/hilorioze/hilot/commit/b9dabf321d580987ad690ac0fd34a97ea058bcb3))
* skip channel and profile links when downloading media ([f5e3f1d](https://github.com/hilorioze/hilot/commit/f5e3f1da67e1d7b0bda13551202cbfc4ffc23ce3))

## [0.3.1](https://github.com/hilorioze/hilot/compare/v0.3.0...v0.3.1) (2026-12-13)


### Bug Fixes

* break dependency cycle of account presence ([289b917](https://github.com/hilorioze/hilot/commit/289b917cc42081b336ee9944acdda1fc4000154c))

## [0.3.0](https://github.com/hilorioze/hilot/compare/v0.2.1...v0.3.0) (2026-12-13)


### Features

* send and read at once after owner activity ([6f5aa8d](https://github.com/hilorioze/hilot/commit/6f5aa8d717358077ac888752c3c28fc074335986))

## [0.2.1](https://github.com/hilorioze/hilot/compare/v0.2.0...v0.2.1) (2026-12-13)


### Bug Fixes

* wait for deliveries before stopping ([80ddfa3](https://github.com/hilorioze/hilot/commit/80ddfa3d6a774695488b7af25786d8f4cf83f201))

## [0.2.0](https://github.com/hilorioze/hilot/compare/v0.1.0...v0.2.0) (2026-12-13)


### Features

* add commands-only chats ([7d8c3d4](https://github.com/hilorioze/hilot/commit/7d8c3d4c5581b46cd303f82987e484a87d07b06d))
* call off requests by removing reaction ([2fb073c](https://github.com/hilorioze/hilot/commit/2fb073c6386d206c310ab45319c7d3913fbecc21))
* check in to blocked bots ([7e432b0](https://github.com/hilorioze/hilot/commit/7e432b085cba7c8ef1f40c945c1b4ee862d744ee))
* delete expired files from bucket ([296a2e7](https://github.com/hilorioze/hilot/commit/296a2e72f2e0df0210c6e75a8f62759e15c61b1a))
* read commands of other side ([bd9af2c](https://github.com/hilorioze/hilot/commit/bd9af2cd97eb0819b0ad084351842564015e8036))
* schedule sends while offline ([6ebb079](https://github.com/hilorioze/hilot/commit/6ebb079a362a9ef3846e0676441cd02acb5d181d))
* wait for disk space and say so ([77c901d](https://github.com/hilorioze/hilot/commit/77c901dbbecb9645ccf5fac289c81a768d6572a3))


### Bug Fixes

* keep formatting of edited messages ([4144de9](https://github.com/hilorioze/hilot/commit/4144de95c7c07bd1a1b629d09070e0081b45b704))
* leave messages of hilot accounts to their own bots ([2fedf5c](https://github.com/hilorioze/hilot/commit/2fedf5cb6ad5738a3e9515b372f514cc4bfddac2))
* stop deadlocks when storing peers ([5890e31](https://github.com/hilorioze/hilot/commit/5890e310f7526f830fa83004b42ea993530caa42))
