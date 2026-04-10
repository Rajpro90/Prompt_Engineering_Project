import requests  # Library to make HTTP network requests (like opening a webpage)
# Standard Data Science & Plots
import pandas as pd  # Main library for data manipulation (like Excel for Python)
import numpy as np   # optimized library for numerical calculations
import matplotlib.pyplot as plt  # Library for creating charts and graphs
from datetime import datetime, timedelta  # Tools for handling dates and times

# Scikit-Learn (Machine Learning Library)
# These are tools to build, train, and evaluate standard AI models
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit, train_test_split
from sklearn.ensemble import RandomForestRegressor  # The main AI model we use for AQI prediction
from sklearn.preprocessing import MinMaxScaler      # To scale data to 0-1 range (helper for AI)
from sklearn.metrics import mean_absolute_error, mean_squared_error  # To check how accurate our model is
from sklearn.pipeline import Pipeline



# Geocoder (Location Detection) - Optional
# This helps us automatically find where the user is based on their IP address
try:
    import geocoder
    GEOCODER_AVAILABLE = True
except ImportError:
    print("Warning: 'geocoder' library not found. Falling back to API-based auto-location.")
    GEOCODER_AVAILABLE = False

# Open-Meteo (Weather Data)
# Real-time weather data is crucial for accuracy. We use the Open-Meteo API.
import openmeteo_requests
import requests_cache
from retry_requests import retry

# ==========================================
# CONSTANTS & CONFIGURATION
# ==========================================
# This is the secret key to access the World Air Quality Index (WAQI) API.
API_KEY = "24da0fb52646fa4b9ad08d97d043ea86d2c31983"
# The default URL to get data for the current location ("here")
DEFAULT_BASE_URL = "https://api.waqi.info/feed/here/"

# ==========================================
# CLASS 1: AQI Data Fetcher
# Purpose: Connect to the internet and download pollution data.
# ==========================================
class AQIDataFetcher:
    """
    Handles fetching data from WAQI API.
    This class is responsible for the 'E' (Extract) in ETL (Extract, Transform, Load).
    """
    def __init__(self, api_token, lat=None, lon=None):
        """
        Initialize the fetcher.
        If latitude (lat) and longitude (lon) are provided, we target that specific location.
        Otherwise, we fall back to auto-detection ('here').
        """
        self.api_token = api_token
        self.lat = lat
        self.lon = lon
        if lat and lon:
            # Construct URL for specific coordinates
            self.base_url = f"https://api.waqi.info/feed/geo:{lat};{lon}/"
            print(f"Targeting API for specific coordinates: {lat}, {lon}")
        else:
            # Default URL for IP-based location
            self.base_url = DEFAULT_BASE_URL
            print("Targeting API for auto-detected IP location (feed/here/).")

    def fetch_data(self):
        """
        Fetches current data and daily forecast.
        
        Returns three things:
            1. df (DataFrame): A table of historical/forecast AQI data.
            2. metadata (dict): Info about the city (name, lat, lon).
            3. weather_data (dict): Current weather (Temp, Humidity, etc.) for disaster checking.
        """
        # Prepare the 'token' parameter for the API call
        params = {'token': self.api_token}
        
        print(f"Fetching data from WAQI API...")
        try:
            # 1. Send the Request to the Internet
            response = requests.get(self.base_url, params=params)
            response.raise_for_status() # Crash nicely if the internet is down or link is broken
            data = response.json()      # Read the response as JSON (dictionary format)
            
            # 2. Check if API said "OK"
            if data['status'] != 'ok':
                raise ValueError(f"API Error: {data.get('data', 'Unknown error')}")

            # 3. Dig into the JSON to find the daily forecast data
            # Structure is: Data -> Forecast -> Daily -> PM2.5 (Particulate Matter 2.5)
            forecast_data = data['data'].get('forecast', {}).get('daily', {}).get('pm25', [])
            
            # 4. Extract Location Info (City Name, Coordinates)
            city_info = data['data'].get('city', {})
            
            api_city_name = city_info.get('name', 'Unknown')
            final_lat = city_info.get('geo', [0, 0])[0]
            final_lon = city_info.get('geo', [0, 0])[1]
            
            # Override if we have coordinates
            if self.lat and self.lon:
                final_lat = self.lat
                final_lon = self.lon
                
            # Try to fetch generic city name using Geopy (Nominatim)
            try:
                from geopy.geocoders import Nominatim
                geolocator = Nominatim(user_agent="aqi_disaster_app")
                location = geolocator.reverse((final_lat, final_lon), exactly_one=True, language='en')
                
                if location:
                    address = location.raw.get('address', {})
                    # prioritize city -> town -> village -> county
                    better_name = address.get('city') or address.get('town') or address.get('village') or address.get('county')
                    state = address.get('state')
                    
                    if better_name:
                         if state:
                             api_city_name = f"{better_name}, {state}"
                         else:
                             api_city_name = better_name
                         print(f"Refined Location Name (Geopy): {api_city_name}")
            except Exception as e:
                print(f"Geopy refinement failed: {e}")

            metadata = {
                'city': api_city_name,
                'lat': final_lat, 
                'lon': final_lon
            }
            
            # 5. Extract Current Real-Time Conditions
            # We need these to check if a disaster is happening RIGHT NOW.
            iaqi = data['data'].get('iaqi', {})
            current_aqi = data['data'].get('aqi')
            
            # Safe extraction with defaults (v=value), default to standard values if missing
            weather_data = {
                'temp': iaqi.get('t', {}).get('v', 25),      # Temperature (Default 25C)
                'humidity': iaqi.get('h', {}).get('v', 50),  # Humidity (Default 50%)
                'pressure': iaqi.get('p', {}).get('v', 1013), # Pressure (Default 1013 hPa)
                'wind_speed': iaqi.get('w', {}).get('v', 1), # Wind (Default 1 m/s)
                'pm25': iaqi.get('pm25', {}).get('v', 0),    # PM2.5
                'pm10': iaqi.get('pm10', {}).get('v', 0),    # PM10
            }
            
            # Store current AQI in metadata for easy access later
            metadata['current_aqi'] = current_aqi
            metadata['current_pm25'] = weather_data['pm25']
            metadata['current_pm10'] = weather_data['pm10']
            
            if not forecast_data:
                print("No forecast data found in API response.")
                return pd.DataFrame(), metadata, weather_data

            # 6. Convert the list of dictionaries into a Pandas DataFrame (Table)
            records = []
            for item in forecast_data:
                records.append({
                    'dt': pd.to_datetime(item['day']), # Parse string date to Date Object
                    'aqi': item['avg'],                # Average AQI for the day
                    'min': item['min'],                # Min AQI
                    'max': item['max']                 # Max AQI
                })
            
            df = pd.DataFrame(records)
            df.set_index('dt', inplace=True) # Use the Date as the row index
            df.sort_index(inplace=True)      # Sort Oldest -> Newest
            
            # Log what we found
            print(f"Current Real-Time AQI: {current_aqi}")
            print(f"Confirmed Station: {metadata['city']} (Lat: {metadata['lat']}, Lon: {metadata['lon']})")
            
            return df, metadata, weather_data

        except requests.exceptions.RequestException as e:
            print(f"Error fetching data: {e}")
            return pd.DataFrame(), {}, {}

# ==========================================
# CLASS 2: Data Preprocessor
# Purpose: Clean and prepare data for the AI.
# IMPORTANT: AI needs lots of data. The API only gives ~7 days.
# We "Augment" (fake) older history to help the AI learn general patterns.
# ==========================================
class DataPreprocessor:
    """
    Handles data cleaning, filling missing values, and feature engineering.
    """
    def preprocess_and_augment(self, df):
        """
        1. Preprocesses the real data.
        2. AUGMENTS it with synthetic history because 7-10 days is NOT enough for training.
        """
        if df.empty:
            print("DataFrame is empty. Skipping preprocessing.")
            return df

        print("Preprocessing data...")
        
        # --- STEP 1: Augmentation (Creating Synthetic History) ---
        # We calculate the Mean (Average) and Std Dev (Variation) of the real data.
        # Then we generate 60 days of fake data that statistically looks like the real data.
        real_mean = df['aqi'].mean()
        real_std = df['aqi'].std() if len(df) > 1 else 10
        
        if np.isnan(real_std): real_std = 10 # Safety check
        
        last_date = df.index[-1]
        start_date = last_date - timedelta(days=60) # Go back 60 days
        synthetic_dates = pd.date_range(start=start_date, end=last_date - timedelta(days=1), freq='D')
        
        # Generate the numbers
        synthetic_aqi = []
        val = real_mean
        for _ in range(len(synthetic_dates)):
            # Random Walk: New Value = Old Value + Random Noise
            val += np.random.normal(0, real_std * 0.5) 
            val = max(10, min(500, val))  # Keep it within realistic bounds (0-500)
            synthetic_aqi.append(val)
            
        # Create a DataFrame for the fake data
        df_synthetic = pd.DataFrame({
            'aqi': synthetic_aqi,
            'min': [v - 10 for v in synthetic_aqi], # Guess min
            'max': [v + 10 for v in synthetic_aqi]  # Guess max
        }, index=synthetic_dates)
        
        # Combine Fake History + Real Recent Data
        df_final = pd.concat([df_synthetic, df])
        df_final.sort_index(inplace=True)
        # If there's an overlap, keep the real data (last one)
        df_final = df_final[~df_final.index.duplicated(keep='last')]
        
        print(f"Augmented data size: {len(df_final)} records (Synthetic + Real)")

        # --- STEP 2: Feature Engineering (Creating Helper Columns) ---
        # AI works better if you give it hints like "What day of the week is it?"
        
        df_final['day_of_week'] = df_final.index.dayofweek # 0=Mon, 6=Sun
        df_final['month'] = df_final.index.month
        
        # Cyclical Encoding:
        # We use Sin/Cos so the AI understands that Sunday (6) is close to Monday (0).
        df_final['day_sin'] = np.sin(2 * np.pi * df_final['day_of_week'] / 7)
        df_final['day_cos'] = np.cos(2 * np.pi * df_final['day_of_week'] / 7)

        # --- STEP 3: Lag Features (Looking into the past) ---
        # To predict today, we need to know what happened Yesterday (Lag 1), Day Before (Lag 2), etc.
        target_col = 'aqi'
        for lag in [1, 2, 3]: # Create columns: lag_1d, lag_2d, lag_3d
            df_final[f'lag_{lag}d'] = df_final[target_col].shift(lag)

        # The first 3 rows will now be empty (NaN) because they don't have enough history. Drop them.
        df_final.dropna(inplace=True)
        
        print(f"Data shape after preprocessing: {df_final.shape}")
        return df_final

# ==========================================
# CLASS 3: Disaster Data Generator
# Purpose: Create a practice dataset for the Disaster AI.
# Since real disasters are rare, we teach the AI using "Rules" on fake data.
# ==========================================
class DisasterDataGenerator:
    """
    Generates synthetic dataset for Disaster Prediction training.
    """
    def generate_synthetic_data(self, num_samples=1000):
        print(f"\n--- Generating Synthetic Disaster Dataset ({num_samples} records) ---")
        
        np.random.seed(42) # Ensure we get the same random numbers every time
        
        # 1. Create random weather/pollution conditions
        data = {
            'aqi': np.random.randint(10, 500, num_samples),
            'pm25': np.random.randint(5, 400, num_samples),
            'pm10': np.random.randint(10, 500, num_samples),
            'temp': np.random.uniform(5, 50, num_samples),       # Celsius
            'humidity': np.random.uniform(10, 100, num_samples), # Percentage
            'pressure': np.random.uniform(980, 1050, num_samples), # Atmospheric Pressure
            'wind_speed': np.random.uniform(0, 50, num_samples),   # m/s
            'rainfall': np.random.choice([0, 1], size=num_samples, p=[0.7, 0.3]) * np.random.uniform(0, 100, num_samples) # Rain in mm
        }
        
        df = pd.DataFrame(data)
        
        # 2. Label the Data (Teach the AI what a disaster looks like)
        # We manually define rules. If a row meets these rules, we label it as a disaster.
        disaster_labels = []
        for _, row in df.iterrows():
            disaster_type = "No Disaster"
            
            # Rule 1: Pollution Emergency
            if row['aqi'] > 350 or row['pm25'] > 300:
                disaster_type = "Air Pollution Emergency"
                
            # Rule 2: Heatwave (Very Hot)
            elif row['temp'] > 42:
                disaster_type = "Heatwave"
                
            # Rule 3: Storm/Flood (Heavy Rain + Wind OR Low Pressure)
            elif (row['rainfall'] > 80 and row['wind_speed'] > 30) or (row['pressure'] < 990):
                disaster_type = "Storm/Flood Risk"
            
            # Rule 4: Heat Stress (Hot + Humid)
            elif row['temp'] > 35 and row['humidity'] > 80:
                disaster_type = "Heat Stress"
                
            disaster_labels.append(disaster_type)
            
        df['disaster_label'] = disaster_labels
        
        # Display stats
        print(f"Dataset Generated. Disaster Rate: {sum([1 for x in disaster_labels if x != 'No Disaster'])/num_samples:.2%}")
        return df

# ==========================================
# CLASS 4: Disaster Predictor
# Purpose: The Brain that checks for Disasters.
# It uses a Random Forest Classifier (Multi-class Classification).
# ==========================================
class DisasterPredictor:
    """
    Handles training and prediction for Disaster Risk.
    """
    def __init__(self):
        self.model = None
        # The input columns the model will look at
        self.features = ['aqi', 'pm25', 'pm10', 'temp', 'humidity', 'pressure', 'wind_speed', 'rainfall']
        
    def train_model(self, df):
        print("\n--- Training Disaster Prediction Model (Multi-Class) ---")
        
        X = df[self.features]        # Inputs
        y = df['disaster_label']     # Output (Label)
        
        # Split data: 80% for training, 20% for testing
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        # Create and Train the Random Forest Classifier
        from sklearn.ensemble import RandomForestClassifier
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.model.fit(X_train, y_train)
        
        # Evaluate Accuracy
        y_pred = self.model.predict(X_test)
        from sklearn.metrics import accuracy_score
        
        print(f"Model Accuracy: {accuracy_score(y_test, y_pred):.2%}")
        
        # Show which features resulted in the decision (Interpretation)
        importance = self.model.feature_importances_
        feature_importance_df = pd.DataFrame({'Feature': self.features, 'Importance': importance})
        print("\nFeature Importance (What matters most?):\n", feature_importance_df.sort_values(by='Importance', ascending=False))
        
        return self.model

    def predict_risk(self, input_data):
        """
        Predicts disaster risk for a single set of conditions.
        Returns: 
           1. predicted_class (String): Name of disaster or "No Disaster"
           2. confidence (Float): How sure the model is (0-100%)
        """
        # Convert input dictionary to DataFrame
        df_in = pd.DataFrame([input_data])
        
        # Ensure all required columns exist (fill missing with 0)
        for col in self.features:
            if col not in df_in.columns:
                df_in[col] = 0
                
        # Get Probabilities (Confidence) for each class
        probs = self.model.predict_proba(df_in[self.features])[0]
        classes = self.model.classes_
        
        # Find the Winner
        max_idx = np.argmax(probs)
        predicted_class = classes[max_idx]
        confidence = probs[max_idx] * 100
        
        return predicted_class, confidence

# ==========================================
# CLASS 5: Weather Fetcher
# Purpose: Get Real Weather Forecasts from Open-Meteo API.
# Why? Because AQI depends heavily on weather (Wind blows smoke away, Rain washes it).
# ==========================================
class WeatherFetcher:
    """
    Fetches real weather forecast data using Open-Meteo API.
    """
    def __init__(self):
        # Setup caching (so we don't ban ourselves by requesting too much)
        self.cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
        self.retry_session = retry(self.cache_session, retries=5, backoff_factor=0.2)
        self.openmeteo = openmeteo_requests.Client(session=self.retry_session)
        self.url = "https://api.open-meteo.com/v1/forecast"

    def get_7_day_forecast(self, lat, lon):
        """
        Fetches 7-day forecast for specific location.
        Returns a DataFrame with daily aggregated weather metrics.
        """
        print(f"\n--- Fetching Real Weather Forecast from Open-Meteo for ({lat}, {lon}) ---")
        
        # Request parameters for Open-Meteo
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ["temperature_2m", "relative_humidity_2m", "rain", "surface_pressure", "wind_speed_10m"],
            "forecast_days": 8 # Fetch extra to be safe
        }
        
        try:
            # 1. Call API
            responses = self.openmeteo.weather_api(self.url, params=params)
            response = responses[0]
            
            # 2. Extract Hourly Data
            hourly = response.Hourly()
            
            # Create a dictionary for DataFrame structure
            hourly_data = {
                "date": pd.to_datetime(hourly.Time(), unit="s", utc=False)
            }
            
            # Extract values (0=Temp, 1=Humidity, etc... based on order in params)
            hourly_data["temp"] = hourly.Variables(0).ValuesAsNumpy()
            hourly_data["humidity"] = hourly.Variables(1).ValuesAsNumpy()
            hourly_data["rain"] = hourly.Variables(2).ValuesAsNumpy()
            hourly_data["pressure"] = hourly.Variables(3).ValuesAsNumpy()
            hourly_data["wind_speed"] = hourly.Variables(4).ValuesAsNumpy()
            
            df_hourly = pd.DataFrame(data=hourly_data)
            
            # 3. Aggregation (Turn Hourly Data into Daily Data)
            # We need one row per day.
            df_hourly['date_only'] = df_hourly['date'].dt.date
            
            # Logic:
            # - Temp: Max temp of the day (important for heatwaves)
            # - Humidity: Average humidity
            # - Rain: Total rain (Sum)
            # - Wind: Max wind speed
            df_daily = df_hourly.groupby('date_only').agg({
                'temp': 'max',
                'humidity': 'mean',
                'rain': 'sum',
                'pressure': 'mean',
                'wind_speed': 'max'
            }).reset_index()
            
            print("Successfully fetched and processed weather forecast.")
            return df_daily
            
        except Exception as e:
            print(f"Error fetching Open-Meteo data: {e}")
            return pd.DataFrame()

# ==========================================
# CLASS 6: AQI Models
# Purpose: Train AI to predict future AQI numbers.
# We include the Random Forest model:
# 1. Random Forest (Robust, Good for structured data)
# ==========================================
class AQIModels:
    
    def train_random_forest(self, df, target_col='aqi'):
        """
        Trains a Random Forest Regressor.
        """
        print("\n--- Training Random Forest Regressor ---")
        
        # 1. Prepare Data
        # X (Features) = Everything except target and proxies
        features = [c for c in df.columns if c not in [target_col, 'min', 'max']] 
        X = df[features]
        y = df[target_col]

        # 2. Split Data (Respecting Time)
        # We don't shuffle randomly! We split by date (Past -> Train, Future -> Test)
        test_size = int(len(df) * 0.2)
        X_train, X_test = X.iloc[:-test_size], X.iloc[-test_size:]
        y_train, y_test = y.iloc[:-test_size], y.iloc[-test_size:]

        # 3. Hyperparameter Tuning (Finding best settings)
        param_grid = {
            'n_estimators': [50, 100],  # Try 50 trees and 100 trees
            'max_depth': [5, 10, None], # Limit depth to prevent overfitting
        }

        rf_model = RandomForestRegressor(random_state=42)
        tscv = TimeSeriesSplit(n_splits=3) # Cross-validator for time-series
        
        grid_search = GridSearchCV(
            estimator=rf_model,
            param_grid=param_grid,
            cv=tscv,
            scoring='neg_mean_absolute_error',
            n_jobs=-1
        )
        
        grid_search.fit(X_train, y_train)
        best_rf = grid_search.best_estimator_
        
        # 4. Evaluate
        predictions = best_rf.predict(X_test)
        mae = mean_absolute_error(y_test, predictions)
        
        print(f"Best RF Parameters: {grid_search.best_params_}")
        print(f"Random Forest MAE (Error): {mae:.2f}")
        
        return best_rf, mae



    def generate_forecast(self, model, df, metadata, disaster_predictor, weather_fetcher=None, days=7):
        """
        Generates a 7-day forecast.
        It does TWO things:
        1. Predicts nominal AQI using the trained AQI Model.
        2. Checks for Disaster Risk using the Disaster Model + Real Weather.
        """
        print(f"\n--- Generating {days} Day Forecast ---")
        
        # Step A: Get Weather Conditions for the next 7 days
        weather_forecast_df = pd.DataFrame()
        if weather_fetcher and 'lat' in metadata and 'lon' in metadata:
            weather_forecast_df = weather_fetcher.get_7_day_forecast(metadata['lat'], metadata['lon'])
        
        # Step B: Prepare for Recursive Prediction
        # We start from the last known data point.
        last_date = df.index[-1]
        future_dates = [last_date + timedelta(days=i) for i in range(1, days + 1)]
        forecast_values = []
        disaster_predictions = []
        
        # Store last 3 AQI values to use as 'lags' for the first prediction
        past_aqi = [df.iloc[-i]['aqi'] for i in range(3, 0, -1)] 
        
        for future_date in future_dates:
            # 1. Prepare Features for the AQI Model
            day_of_week = future_date.dayofweek
            day_sin = np.sin(2 * np.pi * day_of_week / 7)
            day_cos = np.cos(2 * np.pi * day_of_week / 7)
            
            # The inputs are yesterday's values (which we track in past_aqi)
            lag_1d = past_aqi[-1]
            lag_2d = past_aqi[-2]
            lag_3d = past_aqi[-3]
            
            input_data = pd.DataFrame([{
                'day_of_week': day_of_week,
                'month': future_date.month,
                'day_sin': day_sin,
                'day_cos': day_cos,
                'lag_1d': lag_1d,
                'lag_2d': lag_2d,
                'lag_3d': lag_3d
            }])
            
            # 2. Predict AQI for this day
            pred_aqi = model.predict(input_data)[0]
            forecast_values.append(pred_aqi)
            
            # 3. Predict DISASTER RISK (Merging AQI + Weather)
            sim_weather = {}
            
            # Find the weather forecast for this specific date
            real_weather_row = pd.DataFrame()
            if not weather_forecast_df.empty:
                target_date_date = future_date.date()
                real_weather_row = weather_forecast_df[weather_forecast_df['date_only'] == target_date_date]
            
            if not real_weather_row.empty:
                # USE REAL WEATHER DATA
                row = real_weather_row.iloc[0]
                sim_weather = {
                    'aqi': pred_aqi,
                    'pm25': pred_aqi * 0.9, # Estimate PM2.5 from AQI
                    'pm10': pred_aqi * 1.1, # Estimate PM10 from AQI
                    'temp': row['temp'],
                    'humidity': row['humidity'],
                    'pressure': row['pressure'],
                    'wind_speed': row['wind_speed'],
                    'rainfall': row['rain']
                }
            else:
                # FALLBACK: If weather API fails, assume average random conditions
                sim_weather = {
                    'aqi': pred_aqi,
                    'pm25': pred_aqi * 0.9, 
                    'pm10': pred_aqi * 1.1, 
                    'temp': np.random.uniform(25, 45), 
                    'humidity': np.random.uniform(30, 90),
                    'pressure': 1010,
                    'wind_speed': np.random.uniform(5, 20),
                    'rainfall': 0
                }
            
            # Ask Disaster Model: "Is this a disaster?"
            risk_pred, risk_conf = disaster_predictor.predict_risk(sim_weather)
            
            if risk_pred == "No Disaster":
                 disaster_predictions.append(f"None")
            else:
                 disaster_predictions.append(f"{risk_pred} ({risk_conf:.0f}%)")
            
            # Update 'past_aqi' list so the next loop uses THIS predicted AQI as 'yesterday'
            past_aqi.append(pred_aqi)
            past_aqi.pop(0)
        
        # Step C: Format Output Table
        forecast_df = pd.DataFrame({
            'Day': [f"Day-{i}" for i in range(1, days + 1)],
            'Date': [d.strftime('%Y-%m-%d') for d in future_dates],
            'Location': [metadata.get('city', 'Unknown')] * days,
            'Latitude': [metadata.get('lat', 0)] * days,
            'Longitude': [metadata.get('lon', 0)] * days,
            'Predicted AQI': [round(x, 2) for x in forecast_values],
            'Status': [self._get_aqi_status(x) for x in forecast_values],
            'Disaster Risk': disaster_predictions
        })
        return forecast_df

    def generate_hourly_forecast(self, current_aqi_pred):
        """
        Generates a 24-hour hourly forecast.
        Since we don't have hourly models, we simulate a 'Diurnal' (Daily) curve.
        Pollution is usually lower at noon (wind) and higher at night/morning.
        """
        print("\n--- Generating 24-Hour Hourly Forecast (Simulated) ---")
        
        hourly_aqi = []
        
        # Standard Pollution Curve Factors (00:00 to 23:00)
        diurnal_profile = [
            0.8, 0.75, 0.7, 0.7, 0.75, 0.85, 1.0, 1.2, 1.3, 1.2, # Morning Peak
            1.1, 1.0, 0.9, 0.9, 0.95, 1.0, 1.1, 1.2, 1.3, 1.25, # Afternoon Low, Evening Peak
            1.15, 1.0, 0.9, 0.85                                # Night drop
        ]
        
        # Calculate Scale to match the Daily Average Prediction
        profile_mean = sum(diurnal_profile) / 24
        scaling_factor = current_aqi_pred / profile_mean
        
        current_hour_idx = datetime.now().hour
        
        future_hours = []
        for i in range(24):
            # Calculate actual hour index (wrapping around 24)
            h_idx = (current_hour_idx + 1 + i) % 24
            time_str = (datetime.now() + timedelta(hours=i+1)).strftime("%Y-%m-%d %H:00")
            
            # Apply profile factor
            predicted_h_aqi = diurnal_profile[h_idx] * scaling_factor
            
            future_hours.append({
                'Time': time_str,
                'Predicted AQI': round(predicted_h_aqi, 2),
                'Status': self._get_aqi_status(predicted_h_aqi)
            })
            
        return pd.DataFrame(future_hours)

    def _get_aqi_status(self, aqi):
        """
        Helper: Convert AQI number to descriptive text (color scale).
        """
        if aqi <= 50: return "Good"
        elif aqi <= 100: return "Moderate"
        elif aqi <= 150: return "Unhealthy for Sensitive Groups"
        elif aqi <= 200: return "Unhealthy"
        elif aqi <= 300: return "Very Unhealthy"
        else: return "Hazardous"

# ==========================================
# UTILITY HELPER FUNCTIONS
# ==========================================
def detect_user_location():
    """
    Explicitly detects user location using IP-based geocoding.
    Returns lat, lon or None, None if failed.
    """
    if not GEOCODER_AVAILABLE:
        return None, None
        
    print("\n--- Step 1: Detecting User Location ---")
    try:
        g = geocoder.ip('me')
        if g.ok:
            print(f"Success! Detected Location: {g.city}, {g.country}")
            print(f"Coordinates: {g.lat}, {g.lng}")
            return g.lat, g.lng
        else:
            print("Could not detect location from IP. Will rely on API default.")
            return None, None
    except Exception as e:
        print(f"Location detection failed: {e}")
        return None, None

# ==========================================
# MAIN EXECUTION FLOW
# This runs when you type 'python aqi_pipeline.py'
# ==========================================
if __name__ == "__main__":
    print("Initializing AQI & Disaster Prediction Pipeline...")
    
    # 1. Location Detection
    user_lat, user_lon = detect_user_location()
    
    # 2. Fetch Data (passing detected location)
    print("\n--- Step 2: Fetching Air Quality Data ---")
    fetcher = AQIDataFetcher(api_token=API_KEY, lat=user_lat, lon=user_lon)
    df, metadata, weather_data = fetcher.fetch_data() 
    
    # 3. Disaster Prediction System (Initialize & Train)
    print("\n--- Step 3: Disaster Prediction System Initialization ---")
    
    # A. Generate Synthetic Data for Disaster Training
    disaster_gen = DisasterDataGenerator()
    df_disaster_train = disaster_gen.generate_synthetic_data()
    
    # B. Train the Disaster Model on that data
    disaster_predictor = DisasterPredictor()
    disaster_model = disaster_predictor.train_model(df_disaster_train)
    
    # C. Assess CURRENT Status
    if weather_data:
        print("\n--- Assessing Current Disaster Risk ---")
        current_input = weather_data.copy()
        current_input['aqi'] = metadata.get('current_aqi', 50)
        current_input['pm25'] = metadata.get('current_pm25', 0)
        current_input['pm10'] = metadata.get('current_pm10', 0)
        current_input['rainfall'] = 0 # Assume 0 rain for current moment unless specific API data exists
        
        pred, conf = disaster_predictor.predict_risk(current_input)
        print(f"Current Conditions: Temp={current_input.get('temp')}C, Humidity={current_input.get('humidity')}%, AQI={current_input.get('aqi')}")
        print(f"DISASTER PREDICTION: {pred}")
        print(f"CONFIDENCE: {conf:.2f}%")
        
    # 4. Preprocessing & AQI Model Training
    print("\n--- Step 4: AQI Preprocessing & Model Training ---")
    preprocessor = DataPreprocessor()
    df_processed = preprocessor.preprocess_and_augment(df)

    if not df_processed.empty:
        trainer = AQIModels()
        
        # Train Random Forest
        rf_model, rf_mae = trainer.train_random_forest(df_processed)
        

        
        # 5. Generate Future Forecasts (With Disaster Risk)
        
        # Initialize Weather Fetcher (Open-Meteo) to get accurate future weather
        weather_fetcher = WeatherFetcher()
        
        # A. 7-Day Forecast
        forecast_df = trainer.generate_forecast(rf_model, df_processed, metadata, disaster_predictor, weather_fetcher, days=7)
        
        # B. 24-Hour Forecast (Using Day-1 prediction as the baseline)
        day_1_pred = forecast_df.iloc[0]['Predicted AQI']
        hourly_df = trainer.generate_hourly_forecast(day_1_pred)
        
        # --- FINAL OUTPUT DISPLAY ---
        print("\n=== FINAL RESULTS (Daily Average AQI) ===")
        print(f"Random Forest MAE: {rf_mae:.4f}")

        
        print("\n=== 24-HOUR HOURLY FORECAST ===")
        print(hourly_df.to_string(index=False))
        
        print("\n=== 7-DAY AQI & DISASTER RISK FORECAST (With Open-Meteo Weather) ===")
        print(forecast_df[['Day', 'Date', 'Predicted AQI', 'Status', 'Disaster Risk']].to_string(index=False))
        print("==========================")
