"""Phone validation REST views."""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .validators import validate_phone


class ValidatePhoneView(APIView):
    """POST /api/phone/validate/ — validate phone number + carrier check."""

    def post(self, request):
        phone        = request.data.get('phone', '').strip()
        country_code = request.data.get('country_code', 'US').strip().upper()

        if not phone:
            return Response({'error': 'phone is required'}, status=status.HTTP_400_BAD_REQUEST)

        result = validate_phone(phone, country_code)
        return Response(result)


class CountryListView(APIView):
    """GET /api/phone/countries/ — list supported country codes."""

    def get(self, request):
        import phonenumbers
        supported = []
        for code, regions in phonenumbers.SUPPORTED_REGIONS_FOR_CALLING_CODE.items():
            for region in regions:
                supported.append({
                    'country_code': region,
                    'calling_code': f'+{code}',
                })
        # Sort alphabetically by country code
        supported.sort(key=lambda x: x['country_code'])
        return Response(supported)
