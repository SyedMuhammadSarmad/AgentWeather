
import requests
import pandas as pd 
from src.config import LATITUDE, LONGITUDE, OPENMETEO_AIR_QUALITY_URL, REQUEST_TIMEOUT, OPENMETEO_HISTORICAL_URL, OPENMETEO_RECENT_DATA_URL, OPENWEATHER_URL,OPEN_WEATHER_API_KEY



def fetch_om_air_quality(start:str, end:str) -> pd.DataFrame:
    params = {
	    "latitude": LATITUDE,
	    "longitude": LONGITUDE,
	    "hourly": ["pm10", "pm2_5", "uv_index", "us_aqi"],
        "start_date": start,
	    "end_date": end,
        "timezone":"UTC",
    } 
    
    response = requests.get(OPENMETEO_AIR_QUALITY_URL,params,timeout = REQUEST_TIMEOUT)
    response.raise_for_status()
    json_response = response.json()

    df = pd.DataFrame(json_response["hourly"])
    
    df['time'] = pd.to_datetime(df['time'],utc=True)

    df = df.loc[ df['time'] <= pd.Timestamp.now(tz = "UTC").floor("h")]
  
    df = df.rename(columns = {"pm2_5":"om_pm2_5","pm10":"om_pm10"})

    df = df.drop_duplicates(subset=["time"],keep='first').sort_values("time").reset_index(drop = True)

    return df

def fetch_om_weather(start:str, end:str) -> pd.DataFrame:
    
    '''lets say one-year data we cannot just call archive api with previous year data from now date 
    because the least max 'end' should 7 days ago from present date
    
    |start|---------------------------------|cutoff( 7 days ago) |------------------------------|end|
    

    and we need one fetch the hourly live data and one year historical data

    so for example start = 1/1/25, end  = 1/1/26
    we cannot call with this end because call would failed
    so we would assign a cuttoff date which is current date - 7 

    '''
    
    '''
    LOGIC #1
    shorter and handle more edge cases like 6-month or 4-month  test or outage recovery or old historical month
    
    '''

    cutoff = (pd.Timestamp.now(tz = "UTC") - pd.Timedelta(days = 7)).strftime("%Y-%m-%d")
    dfs = []
    if start<=cutoff:
        params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m"],
        "start_date": start,
        "end_date": min(end, cutoff),
        "timezone":"UTC",
        }

        response = requests.get(url = OPENMETEO_HISTORICAL_URL, params =params ,timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        json_response = response.json()

        archive_df = pd.DataFrame(data=json_response["hourly"])
        archive_df["time"] = pd.to_datetime(archive_df["time"], utc = True)
        archive_df = archive_df.dropna(subset = ["temperature_2m"])

        dfs.append(archive_df)

    if end >= cutoff:
        params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m"],
        "start_date": max(start, cutoff),
        "end_date": end,
        "timezone":"UTC",
        }

        response = requests.get(url = OPENMETEO_RECENT_DATA_URL, params =params ,timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        json_response = response.json()

        forecast_df = pd.DataFrame(data=json_response["hourly"])
        forecast_df["time"] = pd.to_datetime(forecast_df["time"], utc = True)
        forecast_df = forecast_df.loc[ forecast_df['time'] <= pd.Timestamp.now(tz = "UTC").floor("h")]

        dfs.append(forecast_df)

    dfs = pd.concat(dfs,ignore_index = True)

    dfs = dfs.drop_duplicates(subset =["time"],keep="first").sort_values("time").reset_index(drop = True)

    return dfs

    '''
    LOGIC #2
    sounds naturally but it will fail incase of asking limited data or fast testing because it just handle 2 conditons:
    yearly
    live hourlly
    '''

    
    # cutoff = (pd.Timestamp.now(tz = "UTC") - pd.Timedelta(days = 7)).strftime("%Y-%m-%d")
    # dfs = []
    # if start <= (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=365)).strftime("%Y-%m-%d"):
    #     params = {
    #     "latitude": LATITUDE,
    #     "longitude": LONGITUDE,
    #     "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m"],
    #     "start_date": start,
    #     "end_date": cutoff,
    #     "timezone":"UTC",
    #     }

    #     response = requests.get(url = OPENMETEO_HISTORICAL_URL, params =params ,timeout=REQUEST_TIMEOUT)
    #     response.raise_for_status()
    #     json_response_archvive = response.json()

    #     archive_df = pd.DataFrame(data=json_response_archvive["hourly"])
    #     archive_df["time"] = pd.to_datetime(archive_df["time"], utc = True)
        
    #     # if any missing data arrive after the cutoff that openmeteo has not added
    #     archive_df = archive_df.dropna(subset=["temperature_2m"])
        
    #     dfs.append(archive_df)

    #     #fetch remaining 7 days
    #     params = {
    #     "latitude": LATITUDE,
    #     "longitude": LONGITUDE,
    #     "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m"],
    #     "start_date": cutoff ,
    #     "end_date": end,
    #     "timezone":"UTC",
    #     }

    #     response = requests.get(url = OPENMETEO_RECENT_DATA_URL, params =params ,timeout=REQUEST_TIMEOUT)
    #     response.raise_for_status()
    #     json_response_seven_days = response.json()

    #     forecast_df = pd.DataFrame(data=json_response_seven_days["hourly"])
    #     forecast_df["time"] = pd.to_datetime(forecast_df["time"], utc = True)
    #     forecast_df = forecast_df.loc[ forecast_df['time'] <= pd.Timestamp.now(tz = "UTC").floor("h")]

    #     dfs.append(forecast_df)
    
    # else: # call live hourly data(will code laer)
    #     params = {
    #     "latitude": LATITUDE,
    #     "longitude": LONGITUDE,
    #     "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m"],
    #     "start_date": start,
    #     "end_date": end,
    #     "timezone":"UTC",
    #     }
        
        
    #     response = requests.get(url = OPENMETEO_RECENT_DATA_URL, params =params ,timeout=REQUEST_TIMEOUT)
    #     response.raise_for_status()
    #     json_response_hourly = response.json()

    #     forecast_df = pd.DataFrame(data=json_response_hourly["hourly"])
    #     forecast_df["time"] = pd.to_datetime(forecast_df["time"], utc = True)
    #     forecast_df = forecast_df.loc[ forecast_df['time'] <= pd.Timestamp.now(tz = "UTC").floor("h")]
        
    #     dfs.append(forecast_df)

    # dfs = pd.concat(dfs,ignore_index = True)

    # dfs = dfs.drop_duplicates(subset =["time"],keep="first").sort_values("time").reset_index(drop = True)

    # return dfs

def fetch_openweather_air_pollution(start: str, end: str) -> pd.DataFrame:
    if not OPEN_WEATHER_API_KEY:
        raise ValueError("API key not found for openweather")
    response = requests.get(url = OPENWEATHER_URL,
    params = {
    "lat" : LATITUDE,
    "lon" : LONGITUDE,
    "start" : int(pd.Timestamp(start, tz="UTC").timestamp()),
    "end" :  int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23, minutes=59, seconds=59)).timestamp()),
    "appid" : OPEN_WEATHER_API_KEY,
    },
    timeout = REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    json_response = response.json()

    df = pd.json_normalize(json_response["list"])

    df = df.rename(columns={"dt": "time", "main.aqi": "ow_aqi","components.pm2_5":"ow_pm2_5","components.pm10":"ow_pm10","components.co":"co","components.no2":"no2", "components.o3":"o3","components.so2":"so2"})

    df = df[["time", "ow_aqi", "ow_pm2_5","ow_pm10","co","no2","o3","so2"]]

    df['time'] = pd.to_datetime(df['time'],unit="s",utc = True)

    
    df = df.drop_duplicates(subset=["time"], keep="first").sort_values("time").reset_index(drop=True)

    df = df.loc[df["time"] <= pd.Timestamp.now(tz = "UTC").floor("h")]
    

    return df

def fetch_and_fuse(start:str,end:str) ->pd.DataFrame:

    om_aq_df = fetch_om_air_quality(start, end)

    weather_df = fetch_om_weather(start, end)

    ow_df = fetch_openweather_air_pollution(start, end)

    om_df = pd.merge(weather_df, om_aq_df, on="time", how="outer", validate="one_to_one")

    fused_df = pd.merge(om_df, ow_df, on="time", how="outer", validate="one_to_one")

    fused_df["pm2_5"] = fused_df["om_pm2_5"].fillna(fused_df["ow_pm2_5"])

    fused_df["pm10"] = fused_df["om_pm10"].fillna(fused_df["ow_pm10"])  

    fused_df = fused_df.drop(columns=["om_pm2_5", "ow_pm2_5", "om_pm10", "ow_pm10"]) 

    fused_df = fused_df.drop_duplicates(subset=["time"], keep="first").sort_values("time").reset_index(drop=True)

    return fused_df    

if __name__ == "__main__":
    # df = fetch_om_air_quality("2025-11-28", "2026-11-28")
    # print(df.shape)
    # print(df.head(3))
    # print(df.tail(3))

    # df_year = fetch_om_weather("2025-11-28", "2026-11-28")
    # print(df_year.shape)
    # print(df_year.head(2))
    # print(df_year.tail(2))
    # print(df_year.isna().sum())

    # df_recent = fetch_om_weather("2026-11-26","2026-11-28")
    # print(df_recent.shape)
    # print(df_recent.tail(2))

    # df = fetch_openweather_air_pollution("2025-11-29", "2026-11-29")
    # print(df.shape)
    # print(df.head(3))
    # print(df.tail(3))

    fused = fetch_and_fuse("2025-11-29", "2026-11-29")
    print(fused.shape)
    print(fused.columns.tolist())
    print(fused.isna().sum())