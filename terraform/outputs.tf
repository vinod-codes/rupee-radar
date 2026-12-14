output "dashboard_url" {
  description = "Public URL of the Rupee Radar dashboard (via the ALB)."
  value       = "http://${aws_lb.rupee_radar.dns_name}"
}

output "ecr_repository_url" {
  description = "ECR repository to push the Docker image to."
  value       = aws_ecr_repository.rupee_radar.repository_url
}
