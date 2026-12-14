variable "aws_region" {
  description = "AWS region to deploy Rupee Radar into."
  type        = string
  default     = "ap-south-1"
}

variable "image_tag" {
  description = "Docker image tag in ECR to deploy."
  type        = string
  default     = "latest"
}
