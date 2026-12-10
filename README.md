# Data Engineer — Case Study

## About this case study

This case study has two parts. In the first you build a small but complete data product: a pipeline that collects data from a public source of your choice, stores it, models it with SQL and shows it on a simple dashboard. In the second you answer three short questions about running that pipeline in production.

There is no single correct answer. We are interested in the pipeline working, and just as much in the decisions behind it: what you chose, what you deliberately left out, and what you would do differently with more time.

Please limit your work to around 4 hours in total, roughly 3.5 on the build and half an hour on the questions. If you run out of time, stop and write down what is missing. A smaller pipeline that runs is worth more than a larger one that does not.

## Part 1: Build the pipeline

Choose a public data source that keeps producing new records over time, so that there is something to ingest incrementally. It should be free, need no paid account, and give you timestamped records for a few related entities, such as measurements per location or prices per currency. Good options are the [Open-Meteo](https://open-meteo.com/en/docs) weather and air-quality APIs, the [USGS earthquake catalog](https://earthquake.usgs.gov/fdsnws/event/1/) and the [Frankfurter](https://frankfurter.dev/) exchange-rate API. Any source that gives you at least 10,000 rows is fine. Tell us briefly why you chose it.

Everything must run locally: Python and a database that needs no cloud account, such as DuckDB, SQLite or PostgreSQL in Docker. You may write the transformations as plain SQL files or use a framework such as dbt.

1. **Extract.** Write a Python script that pulls data from the source for a time window. The window must be a parameter, with a sensible default. Save every response or file exactly as you received it, organised by source and extraction date, for example `raw/open_meteo/2026-11-06/`, before you transform anything, so that a run can be replayed without calling the source again.
2. **Load.** Load the raw files into your database. Keep the data close to the source at this stage, and record the load timestamp and the source file on each row.
3. **Make it incremental.** Keep a watermark for each thing you extract, for example per endpoint and location, so that each run fetches and loads only what is new, not the full history every time. Running the pipeline twice in a row must not duplicate or change any rows.
4. **Model the data.** Build at least one dimension and one fact table from the raw data, with a clear grain, typed columns, consistent units and timestamps in UTC. Add checks for keys, nulls and the relationship between the fact and the dimension.
5. **Write the metrics.** Build at least three metrics in SQL on top of the model, as views or tables that a dashboard can read directly. Between them they must include a window function, such as a rolling average or a rank; a conditional KPI with a threshold taken from configuration, such as the number of hours above a limit; and a calendar of periods, so that hours or days with no data appear as gaps and are not silently dropped.
6. **Build a dashboard.** Use Streamlit or any other tool you like. It must read the metrics from your database, with a filter on one entity and on the date range, two or three KPIs, two charts and a small table of the most recent rows. Keep it simple: we will not score the design.
7. **Make it runnable.** Provide a single entry point, for example `python run_pipeline.py` or `make run`, that executes steps 1 to 5 in order. We will run it on a clean machine with only Docker and Python installed.
8. **Show that it is incremental.** Run the pipeline at least twice, with new data arriving between two of the runs; running it for two consecutive time windows is fine. Include evidence in your README, such as row counts or run logs, that the later run added only the new data and that repeating a run changed nothing.

Real data is messy, and your chosen source will contain records that are missing, duplicated, late, or revised after they were first published. Decide how to treat them and tell us what you found and what you decided.

We expect the engineering standards you would apply to code a team will maintain: configuration through a file or environment variables with nothing hard-coded and no credentials committed, logging, timeouts and retries on calls to the source, pinned dependencies, and automated tests for the watermark logic and for at least one transformation.

## Part 2: Short questions

Now assume the pipeline is going into production, runs every hour, and feeds a report that a business team reads each morning at 07:00.

Answer the three questions below in the README, in no more than a page in total and with no code. A few sentences each is enough.

1. **Scheduling and failures.** How would you schedule the pipeline, and what should happen when a run fails halfway or the source is unavailable for a few hours?
2. **Source changes.** What should happen when the source adds, removes or renames a field?
3. **Scale.** If the source sent a hundred times more data, which part of your implementation would break first, and what would you change?

## What we look for

| Area | Expectation |
| --- | --- |
| Correctness | The pipeline runs end to end from one command, and the figures on the dashboard can be traced back to the raw data |
| Idempotency and incrementality | Watermarks limit what each run does; repeated runs are safe; new windows add only new data |
| Data modelling | Clear grains, sensible keys, consistent units and timestamps, raw data separated from the model |
| SQL | Window functions, conditional logic and a calendar used correctly, in SQL that is easy to read |
| Data quality | Problems in the source data are found, handled deliberately and covered by checks |
| Engineering quality | Readable, configurable, tested code with a history of meaningful commits |
| Communication | A README that lets us run and understand your work without asking you |

## Deliverables

A private Git repository containing:

- the extraction and load scripts, the SQL for your model and metrics, the tests, the dashboard and the entry point;
- a README with run instructions, your choice of source, your design decisions, the data issues you found, a screenshot of the dashboard, the evidence for step 8 and known limitations;
- your answers to Part 2, in the README.

Please do not commit the raw data or the database file.

## Practical details

Please create your own private repository rather than forking this one, and grant access to [daniel-rosiak](https://github.com/daniel-rosiak) and [ivansinitsyn-cmy](https://github.com/ivansinitsyn-cmy) at least 24 hours before the session.

The session lasts 60 minutes: a 10-minute demo of the pipeline and the dashboard, 20 minutes walking us through the code and your answers, and 30 minutes of Q&A. We may ask you to make a small change to your solution during the session, so please have it ready to run.

The brief is intentionally incomplete. Please state any assumptions you make, and feel free to email the recruiter with questions before the session.

You may use AI tools, as you would in your day-to-day work. However, please be prepared to explain and justify every line and every decision.
