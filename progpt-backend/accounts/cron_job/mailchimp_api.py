import requests
import json
import os

MAILCHIMP_API_KEY = os.getenv("MAILCHIMP_API_KEY")
SERVER_PREFIX = os.getenv("SERVER_PREFIX")
LIST_ID = os.getenv("LIST_ID")


class SendEmailMailChimp:
    def __init__(self, data):
        headers = {
            "Authorization": f"apikey {MAILCHIMP_API_KEY}",
            "Content-Type": "application/json",
        }
        self.data = data
        url = f"https://{SERVER_PREFIX}.api.mailchimp.com/3.0/lists/{LIST_ID}/members"
        self.url = url
        self.headers = headers

    def send_request(self):
        try:
            response = requests.post(self.url, headers=self.headers, data=json.dumps(self.data))
            if response.status_code == 200:
                print("Subscriber added successfully!")
                return True
            else:
                return False
        except Exception as e:
            print("Error:", e)
            return False
