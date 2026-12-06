import logging
import re


class RedactOAuthCallback(logging.Filter):
    callback_query = re.compile(r"(/account/google/login/callback/?)\?[^\s\"]*")

    def filter(self, record):
        message = record.getMessage()
        if self.callback_query.search(message):
            record.msg = self.callback_query.sub(r"\1", message)
            record.args = ()
        return True
