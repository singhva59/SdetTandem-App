output "instance_id" {
  description = "OCID of the created Oracle Always-Free ARM instance."
  value       = oci_core_instance.shorts_runner.id
}

output "public_ip" {
  description = "Public IPv4 address for SSH access."
  value       = oci_core_instance.shorts_runner.public_ip
}

output "ssh_command" {
  description = "SSH command once provisioning finishes."
  value       = "ssh ubuntu@${oci_core_instance.shorts_runner.public_ip}"
}

output "availability_domain" {
  description = "Availability domain used by the instance."
  value       = local.resolved_ad_name
}
