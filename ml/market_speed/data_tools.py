"""
data_tools.py - Shared functions for loading and preparing the Redfin data.

Adapted from the CAI 4510C Project 3 (src/data_tools.py). Changes for MIA:
an optional "extended" feature set, and rows WITHOUT a known future target can be
kept (require_target=False) so the latest window can be forecast.

What it does:
    1. Loads the Redfin CSV and checks that it looks correct.
    2. Builds the prediction target (future median days on market <= 75).
    3. Builds the features for the tabular models and the sequences for the LSTM.
    4. Splits the rows into train / validation / test by date.
    5. Fills missing values and scales the features using the training rows only.

Why it is needed:
    Every step script (classical models, neural networks, HMM, evaluation,
    backtest) must prepare the data in exactly the same way. Keeping the code
    here avoids copies that could slowly drift apart.

How to use it:
    This file is not run directly. Other scripts import it with:
        import data_tools
"""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import config


# ---------------------------------------------------------------------------
# 1. Loading and checking the raw data
# ---------------------------------------------------------------------------

def load_redfin_data(data_file=config.DATA_FILE):
    """
    Read the Redfin CSV file and run basic checks.

    Input:  path to the CSV file.
    Output: DataFrame with one row per ZIP code and month, sorted by ZIP and date.
    """
    if not data_file.exists():
        raise FileNotFoundError(
            "Could not find the dataset at:\n    " + str(data_file) + "\n"
            "Make sure redfin_south_florida_zip_monthly_2023_2026.csv is inside the data/ folder."
        )

    # ZIP codes are read as text so that codes are never treated as numbers.
    data = pd.read_csv(data_file, dtype={config.ZIP_COLUMN: str})

    check_required_columns(data)

    data[config.PERIOD_COLUMN] = pd.to_datetime(data[config.PERIOD_COLUMN])

    check_no_duplicate_zip_months(data)

    data = data.sort_values([config.ZIP_COLUMN, config.PERIOD_COLUMN])
    data = data.reset_index(drop=True)
    return data


def check_required_columns(data):
    """Stop with a clear message if a column the project needs is missing."""
    missing_columns = []
    for column in config.REQUIRED_COLUMNS:
        if column not in data.columns:
            missing_columns.append(column)

    if len(missing_columns) > 0:
        raise ValueError(
            "The dataset is missing these required columns: " + ", ".join(missing_columns)
        )


def check_no_duplicate_zip_months(data):
    """Each ZIP code should appear only once per reporting month."""
    duplicated = data.duplicated([config.ZIP_COLUMN, config.PERIOD_COLUMN])
    number_of_duplicates = int(duplicated.sum())
    if number_of_duplicates > 0:
        raise ValueError(
            "Found " + str(number_of_duplicates) + " duplicated ZIP/month rows. "
            "Each ZIP code should have at most one row per month."
        )


# ---------------------------------------------------------------------------
# 2. Target and features
# ---------------------------------------------------------------------------

def add_future_days_on_market(data):
    """
    Add the column "future_days_on_market".

    For a row that begins in month t, we look up the same ZIP code's median days
    on market in the row that begins in month t+3. That window (t+3 to t+5) does
    not share any months with the current window (t to t+2), so we are predicting
    a genuinely future quarter.

    If the row for month t+3 is missing, the value is left empty (NaN) and the row
    will later be dropped. We never "borrow" a later month to fill the gap.
    """
    horizon = config.FORECAST_HORIZON_MONTHS
    zip_groups = data.groupby(config.ZIP_COLUMN, sort=False)

    future_period = zip_groups[config.PERIOD_COLUMN].shift(-horizon)
    future_days_on_market = zip_groups[config.DAYS_ON_MARKET_COLUMN].shift(-horizon)

    current_month = data[config.PERIOD_COLUMN].dt.to_period("M")
    future_month = future_period.dt.to_period("M")
    future_row_is_exactly_three_months_later = future_month == current_month + horizon

    data["future_days_on_market"] = future_days_on_market.where(future_row_is_exactly_three_months_later)
    return data


def add_three_month_change_features(data):
    """
    Add relative-change features, for example "3-month change: Inventory".

    The value is (current value - value three months earlier) / value three months earlier.
    It is only filled in when the earlier row really is three months earlier;
    otherwise it is left empty and later filled with the training median.
    """
    lag = config.CHANGE_LAG_MONTHS
    zip_groups = data.groupby(config.ZIP_COLUMN, sort=False)
    current_month = data[config.PERIOD_COLUMN].dt.to_period("M")

    previous_period = zip_groups[config.PERIOD_COLUMN].shift(lag)
    previous_month = previous_period.dt.to_period("M")
    previous_row_is_exactly_three_months_earlier = previous_month == current_month - lag

    for column in config.CHANGE_FEATURE_SOURCES:
        previous_value = zip_groups[column].shift(lag)

        # Dividing by zero would give infinity, so zero becomes "missing" instead.
        safe_previous_value = previous_value.replace(0, np.nan)
        relative_change = (data[column] - previous_value) / safe_previous_value

        new_column = config.CHANGE_FEATURE_PREFIX + column
        data[new_column] = relative_change.where(previous_row_is_exactly_three_months_earlier)

    return data


def get_tabular_feature_names(feature_set="base"):
    """Return the numeric feature names used by the classical models and the MLP.

    "base" = the 14 Project 3 features; "extended" adds 8 more Redfin indicators
    and the calendar month (sin/cos)."""
    change_feature_names = []
    for column in config.CHANGE_FEATURE_SOURCES:
        change_feature_names.append(config.CHANGE_FEATURE_PREFIX + column)

    names = config.CURRENT_MARKET_FEATURES + change_feature_names
    if feature_set == "extended":
        names = names + config.EXTRA_MARKET_FEATURES + config.SEASON_FEATURES
    return names


def sequence_feature_names(feature_set="base"):
    """Indicators the LSTM reads for each of the four monthly windows."""
    if feature_set == "extended":
        return config.CURRENT_MARKET_FEATURES + config.EXTRA_MARKET_FEATURES
    return config.CURRENT_MARKET_FEATURES


def add_season_features(data):
    """Calendar month of the window start as sin/cos (December sits next to January)."""
    month = data[config.PERIOD_COLUMN].dt.month
    data["season_sin"] = np.sin(2 * np.pi * month / 12)
    data["season_cos"] = np.cos(2 * np.pi * month / 12)
    return data


def row_has_required_values(row, require_target=True):
    """A row is usable only if its target, current days on market and price are known."""
    if require_target and not np.isfinite(row["future_days_on_market"]):
        return False
    if not np.isfinite(row[config.DAYS_ON_MARKET_COLUMN]):
        return False
    if not np.isfinite(row[config.PRICE_COLUMN]):
        return False
    return True


def months_are_consecutive(period_dates):
    """Return True if the dates are one calendar month apart with no gaps."""
    months = period_dates.dt.to_period("M").to_numpy()
    for index in range(len(months) - 1):
        if months[index + 1] != months[index] + 1:
            return False
    return True


def select_modeling_rows(data, sequence_features=None, require_target=True):
    """
    Keep the rows that can be used for modeling and build the LSTM sequences.

    A row is kept when:
      - its future target, current days on market and current price are known, and
      - the ZIP code has the three previous months with no gaps, so the LSTM
        can read four consecutive windows (t-3, t-2, t-1, t).

    Output:
      modeling_data: DataFrame with one row per usable ZIP/month.
      sequences:     array of shape (rows, 4, 10) with the LSTM inputs.
    """
    selected_rows = []
    selected_sequences = []
    first_usable_position = config.SEQUENCE_LENGTH - 1

    for zip_code, zip_data in data.groupby(config.ZIP_COLUMN, sort=False):
        zip_data = zip_data.sort_values(config.PERIOD_COLUMN).reset_index(drop=True)

        for position in range(first_usable_position, len(zip_data)):
            current_row = zip_data.iloc[position]
            if not row_has_required_values(current_row, require_target):
                continue

            history_start = position - config.SEQUENCE_LENGTH + 1
            history = zip_data.iloc[history_start:position + 1]
            if not months_are_consecutive(history[config.PERIOD_COLUMN]):
                continue

            selected_rows.append(current_row)
            sequence = history[sequence_features or config.CURRENT_MARKET_FEATURES].to_numpy(dtype=float)
            selected_sequences.append(sequence)

    modeling_data = pd.DataFrame(selected_rows).reset_index(drop=True)
    sequences = np.stack(selected_sequences)
    return modeling_data, sequences


def prepare_modeling_data(data_file=config.DATA_FILE, feature_set="base", require_target=True):
    """
    Run the full preparation: load, add target, add features, select usable rows.

    Output:
      modeling_data:  DataFrame with features, "future_days_on_market" and "target".
      sequences:      LSTM input array of shape (rows, 4, 10).
      feature_names:  list with the 14 numeric tabular feature names.
    """
    data = load_redfin_data(data_file)
    data = add_future_days_on_market(data)
    data = add_three_month_change_features(data)
    data = add_season_features(data)

    modeling_data, sequences = select_modeling_rows(data, sequence_feature_names(feature_set), require_target)

    # Label 1 = the market is "liquid": future median days on market is 75 or less.
    is_fast_market = modeling_data["future_days_on_market"] <= config.FAST_MARKET_THRESHOLD_DAYS
    modeling_data["target"] = is_fast_market.astype(int)

    feature_names = get_tabular_feature_names(feature_set)
    return modeling_data, sequences, feature_names


# ---------------------------------------------------------------------------
# 3. Chronological split
# ---------------------------------------------------------------------------

def make_time_split_masks(modeling_data, train_end, validation_start, validation_end,
                          test_start, test_end):
    """
    Split rows by date. We never shuffle rows across time.

    Why chronological splitting: in real use, we train on the past and predict
    the future. A random split would let the model learn from months that come
    after the months it is tested on, which makes the results look better than
    they really are.

    Output: dictionary {"train": mask, "validation": mask, "test": mask} where each
    mask is a True/False array with one value per row.
    """
    period = modeling_data[config.PERIOD_COLUMN]

    train_mask = (period <= pd.Timestamp(train_end)).to_numpy()
    validation_mask = period.between(validation_start, validation_end).to_numpy()
    test_mask = period.between(test_start, test_end).to_numpy()

    masks = {
        "train": train_mask,
        "validation": validation_mask,
        "test": test_mask,
    }
    check_split_is_valid(modeling_data, masks)
    return masks


def make_main_split_masks(modeling_data):
    """Return the train/validation/test masks for the main experiment."""
    return make_time_split_masks(
        modeling_data,
        config.TRAIN_END,
        config.VALIDATION_START,
        config.VALIDATION_END,
        config.TEST_START,
        config.TEST_END,
    )


def check_split_is_valid(modeling_data, masks):
    """
    Make sure every partition has rows and that the temporal gap is respected.

    Why we need a gap: a training row uses information up to five months after
    its start (its target window), and a validation row looks three months back
    (its LSTM history). Without a gap of at least 9 months between start dates,
    the same calendar months would appear in both partitions and the validation
    score would be too optimistic. This is a form of temporal data leakage.
    """
    for split_name, mask in masks.items():
        if mask.sum() == 0:
            raise ValueError("The " + split_name + " partition has no rows. Check the split dates.")

    if masks["train"].sum() < 100:
        raise ValueError("The training partition is too small (fewer than 100 rows).")

    period_month = modeling_data[config.PERIOD_COLUMN].dt.to_period("M")

    pairs_to_check = [("train", "validation"), ("validation", "test")]
    for earlier_split, later_split in pairs_to_check:
        last_month_of_earlier = period_month[masks[earlier_split]].max()
        first_month_of_later = period_month[masks[later_split]].min()

        if last_month_of_earlier + config.MINIMUM_GAP_MONTHS > first_month_of_later:
            raise ValueError(
                "Temporal gap is too small between " + earlier_split + " and " + later_split
                + ": " + str(last_month_of_earlier) + " -> " + str(first_month_of_later)
                + ". At least " + str(config.MINIMUM_GAP_MONTHS) + " months are required."
            )


def get_labels(modeling_data, masks):
    """Return a dictionary with the 0/1 target array for each partition."""
    labels = {}
    for split_name, mask in masks.items():
        labels[split_name] = modeling_data.loc[mask, "target"].to_numpy()
    return labels


# ---------------------------------------------------------------------------
# 4. Filling missing values and scaling
# ---------------------------------------------------------------------------

def build_tabular_preprocessor(feature_names):
    """
    Create the preprocessing steps for the tabular models.

    Numeric features: fill missing values with the training median, then scale
    to mean 0 and standard deviation 1. Scaling matters because the features
    have very different units (prices in the hundreds of thousands, ratios near
    1). Neural networks and Logistic Regression train much better when all
    inputs are on a similar scale.

    County: converted to three 0/1 columns (one-hot encoding).
    """
    numeric_steps = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    county_encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)

    preprocessor = ColumnTransformer([
        ("num", numeric_steps, feature_names),
        ("county", county_encoder, [config.COUNTY_COLUMN]),
    ])
    return preprocessor


def scale_tabular_features(modeling_data, masks, feature_names):
    """
    Fit the preprocessor on the TRAINING rows only, then apply it to every partition.

    Fitting on training rows only is important: if the medians and scaling
    statistics were computed with validation or test rows, information from the
    future would leak into training.

    Output:
      scaled_features: {"train": array, "validation": array, "test": array}
      preprocessor:    the fitted preprocessor (used later for feature names).
    """
    columns = feature_names + [config.COUNTY_COLUMN]
    preprocessor = build_tabular_preprocessor(feature_names)
    preprocessor.fit(modeling_data.loc[masks["train"], columns])

    scaled_features = {}
    for split_name, mask in masks.items():
        transformed = preprocessor.transform(modeling_data.loc[mask, columns])
        scaled_features[split_name] = transformed.astype(np.float32)

    return scaled_features, preprocessor


def scale_sequences(sequences, masks):
    """
    Fill missing values and scale the LSTM sequences, using training rows only.

    The 3D array (rows, 4 time steps, 10 features) is temporarily flattened to
    2D so that each feature gets one median and one mean/std, shared by all four
    time steps.

    Output: {"train": array, "validation": array, "test": array}, each of shape
    (rows, 4, 10).
    """
    number_of_features = sequences.shape[2]

    training_windows = sequences[masks["train"]].reshape(-1, number_of_features)
    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    scaler.fit(imputer.fit_transform(training_windows))

    scaled_sequences = {}
    for split_name, mask in masks.items():
        flat_windows = sequences[mask].reshape(-1, number_of_features)
        flat_scaled = scaler.transform(imputer.transform(flat_windows))
        number_of_rows = int(mask.sum())
        reshaped = flat_scaled.reshape(number_of_rows, config.SEQUENCE_LENGTH, number_of_features)
        scaled_sequences[split_name] = reshaped.astype(np.float32)

    return scaled_sequences


# ---------------------------------------------------------------------------
# 5. Affordable-market segment
# ---------------------------------------------------------------------------

def is_affordable_market(table, price_column=config.PRICE_COLUMN,
                         homes_sold_column=config.HOMES_SOLD_COLUMN):
    """
    Return a True/False Series marking "affordable" ZIP/months.

    Affordable means: median sale price between $300,000 and $550,000 and at
    least 20 homes sold in the current window. This is a market screen, not a
    budget for an individual property, and it is only used as a secondary
    evaluation segment.
    """
    price_in_range = table[price_column].between(config.AFFORDABLE_MIN_PRICE, config.AFFORDABLE_MAX_PRICE)
    enough_sales = table[homes_sold_column].ge(config.AFFORDABLE_MIN_HOMES_SOLD)
    return price_in_range & enough_sales
