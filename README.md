# Earthspeak
Earthspeak and Crowspeak for Devs
[earthspeak_full_mvp_WITH_VALIDATION (2).zip](https://github.com/user-attachments/files/23268505/earthspeak_full_mvp_WITH_VALIDATION.2.zip)
How to run the Mobile (Expo): 
cd app-skeleton
npm install
npx expo install expo-av expo-file-system @react-navigation/native react-native-screens react-native-safe-area-context
npm i @react-navigation/native-stack
npx expo start --tunnel
# press i for iOS Simulator

Server
cd server-fastapi
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi uvicorn
uvicorn main:app --reload --port 8080
