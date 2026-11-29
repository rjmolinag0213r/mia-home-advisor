"""
config.py - All settings for MIA's Market Speed model.

Adapted from the CAI 4510C "Florida Residential Market Intelligence" Project 3
(src/config.py). Changes for MIA: paths point inside ml/market_speed/, and an
"extended" feature set adds more Redfin indicators plus the calendar month.

What it does:
    Stores the file paths, column names, prediction target, train/validation/test
    dates and training settings that every other script uses.

Why it is needed:
    If a date or a threshold were typed in several scripts, they could easily get
    out of sync. Keeping them here guarantees that every step uses the same
    experimental design.

How to use it:
    This file is not run directly. Other scripts import it with:  import config
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------

RANDOM_SEED = 42

# ---------------------------------------------------------------------------
# Folders and files
# ---------------------------------------------------------------------------

# The project folder is the parent of the "src" folder that contains this file.
PROJECT_FOLDER = Path(__file__).resolve().parent   # ml/market_speed/

DATA_FILE = PROJECT_FOLDER / "data" / "redfin_south_florida_zip_monthly_2023_2026.csv"

OUTPUTS_FOLDER = PROJECT_FOLDER / "results"
FIGURES_FOLDER = OUTPUTS_FOLDER / "figures"
RESULTS_FOLDER = OUTPUTS_FOLDER   # results/*.json; figures in results/figures/
TRAINING_LOGS_FOLDER = RESULTS_FOLDER / "training_logs"

# Intermediate files that later steps need, but that are not final deliverables.
DIAGNOSTICS_FOLDER = OUTPUTS_FOLDER / "diagnostics"
PREDICTIONS_FOLDER = DIAGNOSTICS_FOLDER / "predictions"
MODEL_WEIGHTS_FOLDER = DIAGNOSTICS_FOLDER / "model_weights"

# ---------------------------------------------------------------------------
# Column names in the Redfin file
# ---------------------------------------------------------------------------

ZIP_COLUMN = "Region Name"
PERIOD_COLUMN = "Period Begin"
COUNTY_COLUMN = "Source County"
PRICE_COLUMN = "Median Sale Price NSA ($)"
DAYS_ON_MARKET_COLUMN = "Median Days On Market (days)"
HOMES_SOLD_COLUMN = "Homes Sold"
SALE_TO_LIST_COLUMN = "Average Sale To List Ratio (%)"

# Market indicators reported by Redfin for the current three-month window.
# The MLP uses them directly, and the LSTM receives them for four windows in a row.
CURRENT_MARKET_FEATURES = [
    "Median Sale Price NSA ($)",
    "Median Days On Market (days)",
    "Homes Sold",
    "Average Sale To List Ratio (%)",
    "Months Of Supply (months)",
    "Inventory",
    "Pending Sales",
    "Percent Active With Price Drops (%)",
    "Share Sold Below List (%)",
    "Median New Listing Price ($)",
]

# Extra Redfin indicators for the "extended" feature set (all describe the CURRENT
# three-month window, so none of them looks into the future).
EXTRA_MARKET_FEATURES = [
    "Age Of Inventory (days)",
    "Percent Inventory Over 60 Days (%)",
    "Percent Off Market In Two Weeks (%)",
    "Share Sold Above List (%)",
    "Average Sale To Original List Ratio (%)",
    "Median Sale Price Per Sq.Ft. ($)",
    "New Listings",
    "Active Listings",
]
# Calendar month of the window as two smooth numbers (sin, cos), because selling
# speed in South Florida is seasonal.
SEASON_FEATURES = ["season_sin", "season_cos"]

# For these indicators we also add the relative change over the last three months,
# so the tabular models can see whether the market is speeding up or slowing down.
CHANGE_FEATURE_SOURCES = [
    "Median Sale Price NSA ($)",
    "Median Days On Market (days)",
    "Homes Sold",
    "Inventory",
]
CHANGE_LAG_MONTHS = 3
CHANGE_FEATURE_PREFIX = "3-month change: "

# Every column that must exist in the CSV for the project to run.
REQUIRED_COLUMNS = [
    ZIP_COLUMN,
    PERIOD_COLUMN,
    COUNTY_COLUMN,
    HOMES_SOLD_COLUMN,
    SALE_TO_LIST_COLUMN,
] + CURRENT_MARKET_FEATURES

# ---------------------------------------------------------------------------
# Prediction target
# ---------------------------------------------------------------------------

# Redfin reports rolling three-month windows. The row that begins in month t
# covers months t, t+1 and t+2. The target is read from the row that begins in
# month t+3, which covers t+3, t+4 and t+5. Because the two windows share no
# months, the label describes a genuinely future quarter.
FORECAST_HORIZON_MONTHS = 3

# Label 1 ("liquid market") means the future median days on market is 75 or less.
FAST_MARKET_THRESHOLD_DAYS = 75

# The LSTM reads the current window plus the three previous monthly windows.
SEQUENCE_LENGTH = 4

# ---------------------------------------------------------------------------
# Chronological train / validation / test split
# ---------------------------------------------------------------------------
# All dates are the "Period Begin" month of the row.

TRAIN_END = "2024-08-01"
VALIDATION_START = "2025-05-01"
VALIDATION_END = "2025-06-01"
TEST_START = "2026-03-01"
TEST_END = "2026-04-01"

# Temporal gap ("purge") between partitions.
# A training row that begins in month t uses target data up to month t+5.
# A validation row that begins in month v uses LSTM history back to month v-3.
# To keep these source months from overlapping we need t+5 < v-3, which means
# v must be at least t+9. The same rule applies between validation and test.
MINIMUM_GAP_MONTHS = 9

# ---------------------------------------------------------------------------
# "Affordable market" screen (used only as a secondary evaluation segment)
# ---------------------------------------------------------------------------

AFFORDABLE_MIN_PRICE = 300000
AFFORDABLE_MAX_PRICE = 550000
AFFORDABLE_MIN_HOMES_SOLD = 20
AFFORDABLE_SEGMENT_NAME = "affordable_300_550_min20"

# ---------------------------------------------------------------------------
# Neural network training settings (shared by the MLP and the LSTM)
# ---------------------------------------------------------------------------

LEARNING_RATE = 0.001
BATCH_SIZE = 64
MAX_EPOCHS = 40

# Early stopping: stop when validation ROC-AUC has not improved by at least
# MIN_AUC_IMPROVEMENT for EARLY_STOPPING_PATIENCE epochs in a row.
EARLY_STOPPING_PATIENCE = 7
MIN_AUC_IMPROVEMENT = 0.001

# Number of forward passes with dropout switched on (MC Dropout).
MC_DROPOUT_SAMPLES = 20

# ---------------------------------------------------------------------------
# Temporal backtest (three chronological folds)
# ---------------------------------------------------------------------------
# Each fold respects the same 9-month gap rule. Fold 3 uses the same dates as
# the main experiment above.

BACKTEST_FOLDS = [
    {
        "fold": 1,
        "train_end": "2024-05-01",
        "validation_start": "2025-02-01",
        "validation_end": "2025-03-01",
        "test_start": "2025-12-01",
        "test_end": "2026-01-01",
        "test_label": "Dec 2025–Jan 2026",
    },
    {
        "fold": 2,
        "train_end": "2024-07-01",
        "validation_start": "2025-04-01",
        "validation_end": "2025-05-01",
        "test_start": "2026-02-01",
        "test_end": "2026-03-01",
        "test_label": "Feb–Mar 2026",
    },
    {
        "fold": 3,
        "train_end": "2024-08-01",
        "validation_start": "2025-05-01",
        "validation_end": "2025-06-01",
        "test_start": "2026-03-01",
        "test_end": "2026-04-01",
        "test_label": "Mar–Apr 2026",
    },
]


def create_output_folders():
    """Create every output folder if it does not exist yet."""
    folders = [
        FIGURES_FOLDER,
        RESULTS_FOLDER,
        TRAINING_LOGS_FOLDER,
        PREDICTIONS_FOLDER,
        MODEL_WEIGHTS_FOLDER,
    ]
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
