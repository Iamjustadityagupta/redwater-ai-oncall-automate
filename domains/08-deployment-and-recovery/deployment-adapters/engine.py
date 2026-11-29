class LocalOnly:
    def authorize(self,environment):
        if environment!="local-staging": raise PermissionError("No production deployment adapter enabled")
