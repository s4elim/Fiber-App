# Fiber Field Manager

Login and role management (`technician`, `admin`, `root`) with an OpenStreetMap interface for TJ, customer, and OLT points.

## Run locally

```bash
# 1) Create a virtual environment
python -m venv venv
venv\Scripts\activate

# 2) Install packages
pip install -r requirements.txt

# 3) Create the database and root user
flask --app app init-db --password YOUR_PASSWORD

# 4) Start the server
python app.py
```

Open http://127.0.0.1:5000.

## Features

- Add TJ, customer, and OLT points on the map
- Drag pins to update locations
- Use the My Location button to locate the current device
- View KML exports and activity reports
- Manage users, roles, teams, company settings, and logos

## Folder structure

```text
app.py            Application setup and CLI commands
config.py         Environment settings
models.py         Database models
utils.py          Fiber colors and utility functions
routes/           Flask blueprints
templates/        HTML templates
static/           CSS and JavaScript
```
