# Personal Finance Tracker

[![Python Version](https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.30%2B-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![PostgreSQL](https://img.shields.io/badge/postgresql-15%2B-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Code Style: Black](https://img.shields.io/badge/code%20style-black-000000.style=flat-square)](https://github.com/psf/black)

> A modern, self-hosted web application for automated bank statement ingestion, smart transaction categorization, and personal financial analytics.

---

## Key Features

* **Interactive Streamlit Dashboard**  
  Intuitive web user interface for real-time portfolio visualization, monthly spending breakdowns, and category-level deep dives.

* **Automated Statement Ingestion**  
  Parse and clean raw CSV/Excel bank statements with customizable regex sanitization rules configured via `config.yaml`.

* **Robust PostgreSQL Engine**  
  Relational persistence using SQLAlchemy ORM with thread-safe session management and environment-based configuration.

* **Categorization Engine**  
  Rule-based and pattern-matching pipeline to group expenses, track fixed vs. variable costs, and monitor cash flow trends.

---

## Architecture Overview

```text
┌──────────────────────────┐
│   Bank Statements (CSV)  │
└────────────┬─────────────┘
             │
             ▼
┌──────────────────────────┐      ┌──────────────────────────┐
│   Ingestion & Cleaning   │◄─────┤   config.yaml (Rules)    │
└────────────┬─────────────┘      └──────────────────────────┘
             │
             ▼
┌──────────────────────────┐      ┌──────────────────────────┐
│   SQLAlchemy / PG Engine │◄─────┤   .env (Credentials)     │
└────────────┬─────────────┘      └──────────────────────────┘
             │
             ▼
┌──────────────────────────┐
│  PostgreSQL Database     │
└────────────┬─────────────┘
             │
             ▼
┌──────────────────────────┐
│   Streamlit Web Interface│
└──────────────────────────┘