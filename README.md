# Aviation Intelligence: Flight Delay Analytics

I built this project to find out why flights get delayed and which airlines, airports and routes are affected most.

![Power BI Dashboard](docs/dashboard.png)

## What it does
- Cleans about 120,000 flight records with Python
- Stores them in a SQL database and answers questions with 25 queries
- Shows the results in a Power BI dashboard
- Includes a Jupyter notebook with the step-by-step analysis

## What I found
- About 23% of flights arrive 15+ minutes late
- Budget airlines are late more often than the big airlines
- Delays grow through the day, from about 15% in the morning to about 30% in the evening
- Late-arriving aircraft cause the most delay minutes (about 37%)

## Note about the data
The data is a sample dataset I generated, shaped like US flight data. The results show how the project works. They are not facts about real airlines.

## Tools used
Python, SQL (SQLite), Power BI, Jupyter Notebook

## How to run it
1. Install the packages: `pip install -r requirements.txt`
2. Run: `python run_pipeline.py`
3. Open `reports/key_findings.md` for the results

## What I learned
1. I built dashboard for this by myself: linked tables, transformed data, wrote dax quries and built the charts.
2. Learnd setting up python environment, run a data pipeline, work with Git and Github.