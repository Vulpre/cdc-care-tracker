"""
Child Nutritional Status Prediction Model Training Script
Calibrated and labeled with Official WHO Child Growth Standards (WHO-CGS)
LMS Reference Tables (0 - 60 months) & NNC Operation Timbang Plus cutoffs.
For CDC Care Tracker (Child Development Center) - BSIT IT3A

Target Classes:
  - Normal
  - Underweight
  - Severely Underweight
  - Overweight
"""

import os
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
import joblib

from MyNewApp.ml.who_zscore import (
    DAYS_PER_MONTH,
    MAX_WHO_DAYS,
    classify_who_zscores,
    compute_child_zscores,
    get_who_tables,
    inverse_lms,
)

np.random.seed(42)


def generate_who_growth_dataset(n_samples=10000):
    """
    Generates realistic preschool/CDC child growth samples (3-60 months)
    drawn from the official WHO-CGS LMS distributions (lenanthro, weianthro,
    wfhanthro, bmianthro) and labeled via exact WHO Z-score cutoffs.
    """
    tables = get_who_tables()
    ages = np.random.randint(3, 61, size=n_samples)
    genders = np.random.randint(0, 2, size=n_samples)  # 0: Male, 1: Female

    records = []
    for age, gender in zip(ages, genders):
        who_sex = 2 if gender == 1 else 1
        age_days = max(0, min(MAX_WHO_DAYS, int(round(age * DAYS_PER_MONTH))))

        l_h, m_h, s_h = tables['hfa'][(who_sex, age_days)]
        l_w, m_w, s_w = tables['wfa'][(who_sex, age_days)]

        # Sample realistic height Z-score (slightly wider tail to reflect stunting)
        z_h = float(np.random.normal(-0.3, 1.15))
        height = round(max(50.0, min(125.0, inverse_lms(z_h, l_h, m_h, s_h))), 2)

        # Sample across nutritional bands using WHO WAZ / WHZ distributions
        roll = np.random.random()
        if roll < 0.55:
            z_w = float(np.random.normal(0.0, 0.9))
            z_w = max(-1.95, min(1.85, z_w))
        elif roll < 0.77:
            z_w = float(np.random.uniform(-2.98, -2.02))
        elif roll < 0.89:
            z_w = float(np.random.uniform(-4.3, -3.02))
        else:
            # Overweight band: draw above +2 SD relative to weight-for-height/age
            z_w = float(np.random.uniform(1.6, 3.6))

        weight = round(max(2.5, min(35.0, inverse_lms(z_w, l_w, m_w, s_w))), 2)
        bmi = round(weight / ((height / 100.0) ** 2), 2)

        zscores = compute_child_zscores(age, gender, height, weight)
        label = classify_who_zscores(zscores['waz'], zscores['whz'], zscores['baz'])

        records.append({
            'age_months': int(age),
            'gender': int(gender),
            'height_cm': height,
            'weight_kg': weight,
            'bmi': bmi,
            'waz': zscores['waz'],
            'haz': zscores['haz'],
            'whz': zscores['whz'],
            'baz': zscores['baz'],
            'nutritional_status': label,
        })

    return pd.DataFrame(records)


def train_and_save():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(base_dir, 'who_child_growth_dataset.csv')
    model_path = os.path.join(base_dir, 'nutrition_model.pkl')

    print("[1/4] Generating WHO-CGS LMS-calibrated child nutritional dataset...")
    df = generate_who_growth_dataset(n_samples=10000)
    df.to_csv(csv_path, index=False)
    print(f"      Saved dataset ({len(df)} rows) to: {csv_path}")
    print(df['nutritional_status'].value_counts().to_string())

    print("\n[2/4] Preparing features and target...")
    features = ['age_months', 'gender', 'height_cm', 'weight_kg', 'bmi']
    X = df[features]
    y = df['nutritional_status']

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    print("[3/4] Training Random Forest Classifier...")
    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=16,
        random_state=42,
        class_weight='balanced'
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    print(f"      Model Accuracy on Test Set: {acc * 100:.2f}%\n")
    print("Classification Report:")
    print(classification_report(y_test, y_pred))

    print("[4/4] Saving trained model...")
    joblib.dump(model, model_path)
    print(f"      Model saved successfully to: {model_path}")


if __name__ == '__main__':
    train_and_save()
