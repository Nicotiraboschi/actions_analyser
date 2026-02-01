# app.py

from flask import Flask, render_template, jsonify, request
import csv
from datetime import datetime, timedelta, timezone
import matplotlib
# Use non-GUI backend to avoid thread/tkinter issues
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os
import pandas as pd
from io import BytesIO
import base64
import numpy as np
import re
from dateutil import parser
from matplotlib import patheffects

app = Flask(__name__)

# Your data structure to hold actions
actions = []
durations = {}
durations_by_day = {}


def get_group(entry):
    """Map entry 'tag' letter to desired groups: l, p, o, u, w."""
    t = (entry.get('tag') or '').lower()
    if t == 'l':
        return 'ldl'
    if t == 'p':
        return 'palestra'
    if t == 'o':
        return 'other-tasks'
    if t == 'u':
        return 'unavoidable'
    if t == 'w':
        return 'wasted'
    if t == 's':
        return 'spanish'
    # Fallback: try category names if tag missing
    cat = (entry.get('category') or '').lower()
    if cat == 'ldl':
        return 'ldl'
    if cat == 'palestra':
        return 'palestra'
    if cat in ('altro', 'todos'):
        return 'other-tasks'
    if cat == 'spanish':
        return 'spanish'
    return 'unavoidable'

def is_in_last_7_days(entry):
    """Return True if entry's startdate is within the last 7 calendar days (inclusive of today)."""
    start_key = None
    for k in entry.keys():
        if k.lower().replace(' ', '') == 'startdate':
            start_key = k
            break
    if not start_key:
        return False
    try:
        dt = parser.parse(entry[start_key]).date()
    except Exception:
        return False
    today = datetime.now(timezone.utc).date()
    earliest = today - timedelta(days=6)
    return earliest <= dt <= today

def is_in_range(entry, range_key: str):
    """Return True if entry's startdate falls within the selected range.
    range_key: 'week' (last 7 days), 'month' (last 30 days), 'all' (always True).
    """
    start_key = None
    for k in entry.keys():
        if k.lower().replace(' ', '') == 'startdate':
            start_key = k
            break
    if not start_key:
        return range_key == 'all'
    try:
        dt = parser.parse(entry[start_key]).date()
    except Exception:
        return range_key == 'all'
    today = datetime.now(timezone.utc).date()
    if range_key == 'week':
        earliest = today - timedelta(days=6)
        return earliest <= dt <= today
    if range_key == 'month':
        earliest = today - timedelta(days=29)
        return earliest <= dt <= today
    return True


def load_actions():
    # Clear actions and durations when loading actions
    actions.clear()
    durations.clear()

    csv_directory = 'actions'
    for filename in os.listdir(csv_directory):
        if filename.endswith('.csv'):
            file_path = os.path.join(csv_directory, filename)
            # Leggi solo le prime 8 colonne, ignora le colonne extra
            df = pd.read_csv(file_path, usecols=range(8), header=0)
            # Rinomina le colonne per uniformare i nomi chiave
            df.columns = [c.strip().lower().replace(' ', '').replace('(', '').replace(')', '') for c in df.columns]
            actions.extend(df.to_dict('records'))

# Route to serve your main HTML page
@app.route('/')
def index():
    selected_range = (request.args.get('range') or 'week').lower()
    if selected_range not in ('week', 'month', 'all'):
        selected_range = 'week'
    load_actions()
    chart_image = create_pie_chart(actions, selected_range)
    date_chart = create_date_chart(selected_range)
    print(actions)
    # Calcola la somma totale dei minuti di tutte le azioni in base al range
    total_minutes = 0
    for action in actions:
        if not is_in_range(action, selected_range):
            continue
        duration_key = None
        for k in action.keys():
            if k.startswith('duration'):
                duration_key = k
                break
        if duration_key:
            total_minutes += action[duration_key]
    return render_template('index.html', chart_image=chart_image, date_chart=date_chart, durations=durations, actions=actions, total_minutes=total_minutes, selected_range=selected_range)

@app.route('/tasks/<id>')
def get_actions(id):
    selected_range = (request.args.get('range') or 'week').lower()
    if selected_range not in ('week', 'month', 'all'):
        selected_range = 'week'
    load_actions()
    actions_by_tag = [action for action in actions if get_group(action) == id.lower() and is_in_range(action, selected_range)]
    for action in actions_by_tag:
        # Normalize startDate and duration keys for the template
        start_key = None
        duration_key = None
        for k in action.keys():
            if not start_key and k.lower().replace(' ', '') == 'startdate':
                start_key = k
            if not duration_key and k.startswith('duration'):
                duration_key = k
            if start_key and duration_key:
                break
        if start_key:
            action['startDate'] = parser.parse(action[start_key]).strftime('%Y-%m-%d %H:%M:%S')
        if duration_key:
            raw_duration = action[duration_key]
            # Use duration as minutes directly
            action['duration'] = int(round(raw_duration))
    # Per-day totals for the selected tag
    daily_totals = {}
    for action in actions_by_tag:
        # find original startdate key and duration key again
        start_key = None
        duration_key = None
        for k in action.keys():
            if not start_key and k.lower().replace(' ', '') == 'startdate':
                start_key = k
            if not duration_key and k.startswith('duration'):
                duration_key = k
            if start_key and duration_key:
                break
        if start_key and duration_key:
            try:
                day_str = parser.parse(action[start_key]).strftime('%Y-%m-%d')
            except Exception:
                continue
            minutes = int(round(action[duration_key]))
            daily_totals[day_str] = daily_totals.get(day_str, 0) + minutes
    # Calcola la somma totale dei minuti e expected per il tag
    total_minutes = 0
    total_expected = 0
    for action in actions_by_tag:
        duration_key = None
        expected_key = None
        for k in action.keys():
            if k.startswith('duration'):
                duration_key = k
            if k.startswith('expected'):
                expected_key = k
        if duration_key:
            total_minutes += action[duration_key]
        if expected_key:
            try:
                total_expected += int(round(action[expected_key]))
            except Exception:
                pass
    return render_template('tag_actions.html', actions=actions_by_tag, id=id, total_minutes=total_minutes, total_expected=total_expected, selected_range=selected_range, daily_totals=daily_totals)

def create_date_chart(selected_range: str):
    global durations_by_day

    # Initialize cumulative sums for union of all tags across days
    # Sort all dates ascending and apply range-based limit
    all_dates = sorted(durations_by_day.keys())
    if selected_range == 'week':
        dates = all_dates[-7:] if len(all_dates) > 7 else all_dates
    elif selected_range == 'month':
        dates = all_dates[-30:] if len(all_dates) > 30 else all_dates
    else:
        dates = all_dates

    # Union of tags only across selected dates
    all_tags = set()
    for d in dates:
        all_tags.update(durations_by_day.get(d, {}).keys())
    tags_sorted = sorted(all_tags)
    data = {tag: [] for tag in tags_sorted}
    
    # Iterate through each date and collect per-day minutes for each tag
    for date in dates:
        for tag in tags_sorted:
            mins_val = durations_by_day.get(date, {}).get(tag, 0)
            data[tag].append(mins_val)
            
    # Create the plot
    fig, ax = plt.subplots(figsize=(10, 6))
    fig.patch.set_facecolor('black')  # Set to the desired background color
    
    # Plot the data (minutes on Y)
    for tag in data.keys():
        ax.scatter(dates, data[tag], label=tag, linewidth=2, color=durations[tag]['color'], s=40, zorder=3)
        # Annotate points only for 'week' range
        if selected_range == 'week':
            for i, date in enumerate(dates):
                mins = durations_by_day.get(date, {}).get(tag, 0)
                if mins and mins > 0:
                    hours, minutes = divmod(int(mins), 60)
                    label = f"{hours}h {minutes}min" if hours > 0 else f"{minutes}min"
                    txt = ax.annotate(
                        label,
                        (dates[i], data[tag][i]),
                        textcoords="offset points",
                        xytext=(0, -16),  # below the dot
                        ha='center',
                        va='top',
                        color='white',
                        fontsize=9,
                        zorder=5,
                        clip_on=False,
                        bbox=dict(boxstyle="round,pad=0.2", facecolor=(0, 0, 0, 0.6), edgecolor='none')
                    )
                    txt.set_path_effects([patheffects.withStroke(linewidth=2, foreground='black')])
        
    # Set the title and labels
    ax.set_title('Minutes Spent on Tasks', fontsize=20, color='white')
    ax.set_xlabel('Date', fontsize=14, color='white')
    ax.set_ylabel('Minutes', fontsize=14, color='white')
    
    # Set the legend
    ax.legend(loc='upper left', fontsize=12)
    
    # Set the tick labels
    ax.tick_params(axis='x', labelrotation=45, labelsize=12, colors='white')
    ax.tick_params(axis='y', labelsize=12, colors='white')
    
    # Save the chart image to a BytesIO object
    image_stream = BytesIO()
    plt.savefig(image_stream, format='png', bbox_inches='tight', pad_inches=0.1)
    image_stream.seek(0)
    
    # Convert the image to base64 for embedding in HTML
    chart_image = base64.b64encode(image_stream.read()).decode('utf-8')
    
    # Close the figure to prevent accumulation of open figures
    plt.close(fig)
    
    return chart_image
    
def create_pie_chart(data_array, selected_range: str):
    
    global durations_by_day

    fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(aspect="equal"))
    
    fig.patch.set_facecolor('black')  # Set to the desired background color
    
    # Desired groups
    tag_duration_minutes = {'ldl': 0, 'palestra': 0, 'other-tasks': 0, 'wasted': 0, 'unavoidable': 0, 'spanish': 0}
    tag_expected_minutes = {'ldl': 0, 'palestra': 0, 'other-tasks': 0, 'wasted': 0, 'unavoidable': 0, 'spanish': 0}
    durations_by_day.clear()
    for entry in data_array:
        # Consider only selected range
        if not is_in_range(entry, selected_range):
            continue
        # Cerca la chiave giusta per la durata
        duration_key = None
        expected_key = None
        for k in entry.keys():
            if k.startswith('duration'):
                duration_key = k
            if k.startswith('expected'):
                expected_key = k
        if not duration_key or 'tag' not in entry or 'startdate' not in entry:
            print(f"Entry saltata (manca 'duration', 'tag' o 'startdate'): {entry}")
            continue
        tag = get_group(entry)
        duration = entry[duration_key]
        # Use duration as minutes directly
        mins = int(round(duration))
        tag_duration_minutes[tag] += mins
        # Expected minutes, if available
        if expected_key:
            try:
                exp_mins = int(round(entry[expected_key]))
            except Exception:
                exp_mins = 0
            tag_expected_minutes[tag] += exp_mins
        start_date = datetime.strptime(entry['startdate'], '%Y-%m-%dT%H:%M:%S.%fZ')
        formatted_date = start_date.strftime('%Y-%m-%d')
        # Ensure the formatted_date exists in durations_by_day
        if formatted_date not in durations_by_day:
            durations_by_day[formatted_date] = {}
        # Update the duration for the specific tag on the formatted_date
        if tag not in durations_by_day[formatted_date]:
            durations_by_day[formatted_date][tag] = mins
        else:
            durations_by_day[formatted_date][tag] += mins
    print(durations_by_day, 'durations_by_day')
    colors = ['#FF6384', '#36A2EB', '#FFCE56', '#7659C1', '#4BC0C0', '#9966FF']
    task_colors = colors.copy()
    global durations
    # Assign colors in a stable order (spanish after palestra) and include expected totals
    for key in ['ldl', 'palestra', 'spanish', 'other-tasks', 'wasted', 'unavoidable']:
        durations[key] = {
            'duration': tag_duration_minutes.get(key, 0),
            'expected': tag_expected_minutes.get(key, 0),
            'color': task_colors.pop(0)
        }
    data = [tag_duration_minutes.get(key, 0) for key in ['ldl', 'palestra', 'spanish', 'other-tasks', 'wasted', 'unavoidable']]
    labels = ['ldl', 'palestra', 'spanish', 'other-tasks', 'wasted', 'unavoidable']

    def func(pct, allvals):
        # Calcola i minuti reali per questa fetta
        idx = int(round(pct / 100.0 * len(allvals)))
        absolute = int(round(pct / 100.0 * sum(allvals)))
        hours, minutes = divmod(absolute, 60)
        if hours > 0 and minutes > 0:
            return "{:.1f}%\n({:d}h {:d}min)".format(pct, hours, minutes)
        elif hours > 0:
            return "{:.1f}%\n({:d}h)".format(pct, hours)
        else:
            return "{:.1f}%\n({:d}min)".format(pct, minutes)

    wedges, texts, autotexts = ax.pie(data, explode=[0.05] * len(data), labels=labels, autopct=lambda pct: func(pct, data),
                                    textprops=dict(color="black", fontsize=14), colors=colors, startangle=90,
                                    wedgeprops={"edgecolor": "white", 'linewidth': 2, 'antialiased': True})

    # Visualizza ore e minuti nella legenda
    legend_labels = []
    for label in labels:
        minuti = tag_duration_minutes[label]
        ore, min_rest = divmod(minuti, 60)
        if ore > 0:
            legend_labels.append(f'{label} - {ore}h {min_rest}min')
        else:
            legend_labels.append(f'{label} - {min_rest}min')


    # Set the font size for legend labels using prop
    legend = ax.legend(wedges, legend_labels,
                       loc="center left", bbox_to_anchor=(1, 0, 0.5, 1), labelcolor=task_colors,
                       prop={'size': 14})

    for i, patch in enumerate(wedges):
        texts[i].set_color(patch.get_facecolor())
    
    plt.setp(autotexts, size=14, weight="bold")

    # Save the chart image to a BytesIO object
    image_stream = BytesIO()
    plt.savefig(image_stream, format='png', bbox_inches='tight', pad_inches=0.1)
    image_stream.seek(0)
    
    # Convert the image to base64 for embedding in HTML
    chart_image = base64.b64encode(image_stream.read()).decode('utf-8')
    
    # Close the figure to prevent accumulation of open figures
    plt.close(fig)
    
    return chart_image

if __name__ == '__main__':
    app.run(debug=True)
