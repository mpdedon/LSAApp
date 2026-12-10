import re

from django.core.exceptions import ValidationError
from django.db import IntegrityError


NIN_PATTERN = re.compile(r"[0-9]{11}\Z")
NIN_CONFLICT_MESSAGE = "Unable to use this NIN for registration."


def clean_optional_nin(value, profile_model, profile_instance=None):
    if not value or not value.strip():
        return None

    nin = value.strip()
    if not NIN_PATTERN.fullmatch(nin):
        raise ValidationError("The National Identification Number must be exactly 11 digits.")

    matches = profile_model.objects.filter(nin=nin)
    if profile_instance is not None:
        matches = matches.exclude(pk=profile_instance.pk)
    if matches.exists():
        raise ValidationError(NIN_CONFLICT_MESSAGE)
    return nin


def save_registration_form(form):
    try:
        return form.save()
    except IntegrityError as error:
        if 'nin' in str(error).lower() and 'nin' in form.fields:
            form.add_error('nin', NIN_CONFLICT_MESSAGE)
        else:
            form.add_error(None, "We could not complete registration. Please review the details and try again.")
        return None