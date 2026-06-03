"""
Phone number and carrier validation service.
Uses the `phonenumbers` library for format checking, type detection, and carrier info.
"""

import logging
import phonenumbers
from phonenumbers import carrier, geocoder, timezone

logger = logging.getLogger('automation')

# Countries/carriers where OTP delivery is unreliable or blocked
RESTRICTED_COUNTRIES = {'North Korea', 'Cuba', 'Iran'}

VIRTUAL_CARRIER_KEYWORDS = [
    'voip', 'virtual', 'textplus', 'textnow', 'google voice',
    'skype', 'magic jack', 'bandwidth', 'twilio', 'bandwidth.com',
]

MOBILE_TYPES = {
    phonenumbers.PhoneNumberType.MOBILE,
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE,
}


def validate_phone(phone: str, country_code: str = 'US') -> dict:
    """
    Validate a phone number and check OTP delivery likelihood.

    Args:
        phone:        Phone number string (with or without country prefix).
        country_code: ISO 2-letter country code default region.

    Returns:
        dict with keys: valid, country, carrier, number_type,
                        otp_supported, warnings, formatted
    """
    result = {
        'valid': False,
        'country': '',
        'carrier': '',
        'number_type': '',
        'otp_supported': False,
        'warnings': [],
        'formatted': '',
        'e164': '',
    }

    try:
        parsed = phonenumbers.parse(phone, country_code)
    except phonenumbers.NumberParseException as e:
        result['warnings'].append(f"Parse error: {e}")
        return result

    # ── Basic validity ────────────────────────────────────────────────────────
    if not phonenumbers.is_valid_number(parsed):
        result['warnings'].append("Number is not valid for the given region.")
        return result

    if not phonenumbers.is_possible_number(parsed):
        result['warnings'].append("Number is not possible (wrong length).")
        return result

    result['valid'] = True
    result['formatted'] = phonenumbers.format_number(
        parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL
    )
    result['e164'] = phonenumbers.format_number(
        parsed, phonenumbers.PhoneNumberFormat.E164
    )

    # ── Country & carrier ─────────────────────────────────────────────────────
    country_name  = geocoder.country_name_for_number(parsed, 'en')
    carrier_name  = carrier.name_for_number(parsed, 'en')
    num_type      = phonenumbers.number_type(parsed)
    tz_list       = timezone.time_zones_for_number(parsed)

    result['country']     = country_name
    result['carrier']     = carrier_name or 'Unknown'
    result['number_type'] = _type_label(num_type)
    result['timezones']   = list(tz_list)

    # ── OTP support heuristics ────────────────────────────────────────────────
    warnings = []

    if country_name in RESTRICTED_COUNTRIES:
        warnings.append(f"OTP unreliable for {country_name}.")

    if num_type not in MOBILE_TYPES:
        warnings.append("Not a mobile number — OTP may not be deliverable.")

    if carrier_name:
        lower = carrier_name.lower()
        if any(kw in lower for kw in VIRTUAL_CARRIER_KEYWORDS):
            warnings.append(f"'{carrier_name}' appears to be a VoIP/virtual carrier — OTP often blocked.")

    result['otp_supported'] = len(warnings) == 0
    result['warnings']      = warnings

    return result


def _type_label(num_type) -> str:
    labels = {
        phonenumbers.PhoneNumberType.MOBILE:               'Mobile',
        phonenumbers.PhoneNumberType.FIXED_LINE:           'Fixed Line',
        phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: 'Fixed/Mobile',
        phonenumbers.PhoneNumberType.TOLL_FREE:            'Toll Free',
        phonenumbers.PhoneNumberType.PREMIUM_RATE:         'Premium Rate',
        phonenumbers.PhoneNumberType.VOIP:                 'VoIP',
        phonenumbers.PhoneNumberType.PERSONAL_NUMBER:      'Personal Number',
        phonenumbers.PhoneNumberType.PAGER:                'Pager',
        phonenumbers.PhoneNumberType.UAN:                  'UAN',
        phonenumbers.PhoneNumberType.UNKNOWN:              'Unknown',
    }
    return labels.get(num_type, 'Unknown')
