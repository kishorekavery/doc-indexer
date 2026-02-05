class PromptRegistry:
    def __init__(self, config: dict):
        self.config = config
        self.active = config["active"]

    def get(self, prompt_name: str) -> str:
        version = self.active[prompt_name]
        return self.config["vision_prompts"][prompt_name][version]

    def get_version(self, prompt_name: str) -> str:
        return self.active[prompt_name]

