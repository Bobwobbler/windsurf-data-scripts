from fitparse import FitFile
import pandas as pd
import csv
import sys
import os

if len(sys.argv) < 2:
    print("Usage: python extract_speed.py <input.fit> <windfile>")
    sys.exit(1)

input_file = sys.argv[1]
directory = os.path.dirname(input_file)
basename = os.path.basename(input_file)
windfile = sys.argv[2]

###############################
# 010 Import the Garmin file (timestamp, position_lat, position_long, distance, enhanced_speed, enhanced_altitude, heart_rate, sog, cog)
###############################
fit = FitFile(input_file)
desired_fields = ["timestamp", "sog", "cog", "enhanced_speed"]

records = []

for record in fit.get_messages("record"):
    data = record.get_values()
    # Keep only the fields you want
    filtered = {field: data.get(field) for field in desired_fields}
    records.append(filtered)

fit_df = pd.DataFrame(records)
print(f"010 Read in {input_file}")

########################################################################
# 020 Import the Files in the Location, Orientation, Compass
########################################################################
# location.csv: time,seconds_elapsed,altitude,speedAccuracy,bearingAccuracy,latitude,altitudeAboveMeanSeaLevel,bearing,horizontalAccuracy,verticalAccuracy,longitude,speed
# Orientation.csv: time,seconds_elapsed,yaw,qx,qz,roll,qw,qy,pitch
location_df = pd.read_csv("Location.csv")
orientation_df = pd.read_csv("Orientation.csv")
print(f"020 Read in location.csv and Orientation.csv")

########################################################################
# 030 Resample all to 1hz, use average for speed, all others use first entry
########################################################################
location_df["timestamp"] = location_df["time"] / 1e9
orientation_df["timestamp"] = orientation_df["time"] / 1e9
# Round timestamp to nearest second
location_df["timestamp"] = location_df["timestamp"].round().astype(int)
orientation_df["timestamp"] = orientation_df["timestamp"].round().astype(int)
# Downsample to 1 Hz (first sample per second)
location_df_1hz = location_df.groupby("timestamp").first().reset_index()
orientation_df_1hz = orientation_df.groupby("timestamp").first().reset_index()
# Drop the old "time" column, and other we don't need
location_df_1hz = location_df_1hz.drop(columns=["time", "seconds_elapsed", "altitude","speedAccuracy","bearingAccuracy","altitudeAboveMeanSeaLevel","horizontalAccuracy","verticalAccuracy"])
orientation_df_1hz = orientation_df_1hz.drop(columns=["time", "seconds_elapsed", "qx", "qz", "qw", "qy"])

location_df_1hz["timestamp"] = pd.to_datetime(location_df_1hz["timestamp"], unit="s")
orientation_df_1hz["timestamp"] = pd.to_datetime(orientation_df_1hz["timestamp"], unit="s")

#location_df_1hz = location_df_1hz.set_index("timestamp")

print(f"030 Resampled location.csv and Orientation.csv to 1hz")

######################################################################
# 040 Rename pitch to trim, Roll to heel and bearing to heading
######################################################################
if "pitch" in orientation_df.columns:
    orientation_df = orientation_df.rename(columns={"pitch": "trim"})
 
if "roll" in orientation_df.columns:
    orientation_df = orientation_df.rename(columns={"roll": "heel"})
# rename bearing = heading
if "bearing" in orientation_df.columns:
    orientation_df = orientation_df.rename(columns={"bearing": "heading"})
print(f"04 Renamed pitch to trim, Roll to heel and bearing to heading")

###################################################
# 050 Load in wind stats
# Date & Time, Barometer - in Hg, High Bar - in Hg,Low Bar - in Hg,Absolute Pressure - in Hg,Temp - °C,High Temp - °C,Low Temp - °C,Hum - %,High Hum - %,Low Hum - %,Dew Point - °C,High Dew Point - °C,Low Dew Point - °C,Wet Bulb - °C,High Wet Bulb - °C,Low Wet Bulb - °C,Avg Wind Speed - knots,Prevailing Wind Direction,High Wind Speed - knots,High Wind Direction,Wind Chill - °C,Low Wind Chill - °C,Heat Index - °C,High Heat Index - °C,THW Index - °C,High THW Index - °C,Low THW Index - °C,Wind Run - n mi,Rain - in,High Rain Rate - in/h,Heating Degree Days,Cooling Degree Days
# output wanted : timestamp,Temp - °C, Avg Wind Speed - knots,Prevailing Wind Direction,High Wind Speed - knots,High Wind Direction
####################################################

wind_df = pd.read_csv(
    windfile,
    skiprows=5,
    encoding="ISO-8859-1",
    quotechar='"',
    skipinitialspace=True
)

print(f"050 Loaded in windstats")

# Convert the compass directions to degrees
direction_map = {
    "N":   0,
    "NNE": 22.5,
    "NE":  45,
    "ENE": 67.5,
    "E":   90,
    "ESE": 112.5,
    "SE":  135,
    "SSE": 157.5,
    "S":   180,
    "SSW": 202.5,
    "SW":  225,
    "WSW": 247.5,
    "W":   270,
    "WNW": 292.5,
    "NW":  315,
    "NNW": 337.5
}
wind_df["TWD"] = wind_df["Prevailing Wind Direction"].map(direction_map).fillna(-1)
print(f"051 TWD set in Degrees")

wind_df = wind_df.rename(columns={
    "Date & Time": "timestamp",
    "Avg Wind Speed - knots": "TWS"
})
print(f"052 Weather columns renamed")
keep_cols = ["timestamp", "TWS", "TWD"]

wind_df = wind_df[keep_cols]

wind_df["timestamp"] = pd.to_datetime(wind_df["timestamp"], format="%m/%d/%y %I:%M %p")
wind_df = wind_df.set_index("timestamp")
wind_df_1hz = wind_df.resample("1s").ffill().reset_index()
print(f"053 resampled windstats to 1hz")



###################################################
# 060 Merge them together and output to csv
# Chose the Garmin "speed_kmh" in favor of the phone "speed" and phone location in favour of the watch.
# output: timestamp,yaw,heel,trim,altitude,latitude,heading,longitude,speed
#timestamp,position_lat,sog,cog,enhanced_speed,seconds_elapsed,yaw,qx,qz,roll,qw,qy,pitch,latitude,bearing,longitude,speed
####################################################

df_merged =  (
    fit_df
    .merge(orientation_df_1hz, on="timestamp")
    .merge(location_df_1hz, on="timestamp")
    .merge(wind_df_1hz, on="timestamp")
)

output_file = os.path.join(directory, f"output_{os.path.splitext(basename)[0]}.csv")
df_merged.to_csv(output_file, index=False)
print(f"060 Data written to {output_file}")

#print(f"FIT: ",fit_df.iloc[0].to_dict())
#print(f"location: ",location_df_1hz.iloc[0].to_dict())
#print(f"orientation: ",orientation_df_1hz.iloc[0].to_dict())

#print(fit_df["timestamp"].dtype)
#print(orientation_df_1hz["timestamp"].dtype)
#print(location_df_1hz["timestamp"].dtype)



