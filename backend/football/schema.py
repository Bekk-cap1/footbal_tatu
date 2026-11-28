from drf_spectacular.openapi import AutoSchema
from rest_framework.permissions import SAFE_METHODS


class PublicReadSchema(AutoSchema):
    def get_auth(self):
        requirements = super().get_auth()
        if self.method in SAFE_METHODS and {} not in requirements:
            requirements.append({})
        return requirements
