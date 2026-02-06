from channels.middleware import BaseMiddleware
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.conf import settings
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
import jwt
import urllib.parse
from django.contrib.auth import get_user_model
from projects.models import ApiKey
from progpt_backend.utils import decrypt_data

User = get_user_model()


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        # Only extract token from headers, not query parameters
        scope['user'] = AnonymousUser()
        query_string = scope.get('query_string', b'').decode()
        query_params = urllib.parse.parse_qs(query_string)
        token = query_params.get('token', [None])[0]
        ref = query_params.get('ref', [None])[0]
        org_id = query_params.get('org_id', [None])[0]
        scope['org_id'] = org_id
        try:
            # Verify token
            user = await self.get_user_from_token(token, ref)
            scope['user'] = user
            scope['have_ref'] = ref is not None
            scope['shared_ref'] = ref
        except (InvalidToken, TokenError, jwt.PyJWTError) as e:
            # Invalid token, user remains AnonymousUser
            pass
        # if 'headers' in scope:
        #     headers = dict(scope['headers'])
        #     if b'authorization' in headers:
        #         auth_header = headers[b'authorization'].decode()
        #         if auth_header.startswith('Bearer '):
        #             token = auth_header.split(' ')[1]
        #             try:
        #                 # Verify token
        #                 user = await self.get_user_from_token(token)
        #                 scope['user'] = user
        #             except (InvalidToken, TokenError, jwt.PyJWTError) as e:
        #                 # Invalid token, user remains AnonymousUser
        #                 pass

        return await super().__call__(scope, receive, send)

    @database_sync_to_async
    def get_user_from_token(self, token, ref):
        try:
            if token:
                access_token = AccessToken(token)
                user_id = access_token.get('user_id')
                user = User.objects.get(id=user_id)
            elif ref:
                custom_token = decrypt_data(ref)
                user = ApiKey.objects.get(key=custom_token)
            else:
                user = AnonymousUser()
            return user
        except (User.DoesNotExist, ApiKey.DoesNotExist):
            return AnonymousUser()
        except Exception as e:
            return AnonymousUser()
