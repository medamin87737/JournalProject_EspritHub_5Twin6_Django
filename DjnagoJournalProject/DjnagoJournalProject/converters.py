class ObjectIdConverter:
    """URL segment for a MongoDB ObjectId (24 hexadecimal characters)."""

    regex = '[0-9a-fA-F]{24}'

    def to_python(self, value):
        return value

    def to_url(self, value):
        return str(value)
