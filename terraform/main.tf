resource "proxmox_virtual_environment_vm" "application" {
  name            = var.vm_name
  node_name       = var.node_name
  description     = "Managed by the private PaaS"
  stop_on_destroy = true

  clone {
    vm_id        = var.template_vm_id
    node_name    = var.node_name
    full         = false
  }

  agent {
    enabled = false
  }

  cpu {
    cores = 1
  }

  memory {
    dedicated = 1024
  }

  initialization {
    datastore_id = var.datastore_id

    ip_config {
      ipv4 {
        address = var.vm_ip_cidr
        gateway = var.gateway
      }
    }

    user_account {
      username = "ubuntu"
      keys     = [var.ssh_public_key]
    }
  }

  network_device {
    bridge = var.bridge
    model  = "virtio"
  }

  operating_system {
    type = "l26"
  }

  provisioner "file" {
    source      = "${path.module}/../scripts/deploy_flask.sh"
    destination = "/tmp/deploy_flask.sh"
  }

  provisioner "remote-exec" {
    inline = [
      "chmod 0755 /tmp/deploy_flask.sh",
      "sudo /tmp/deploy_flask.sh ${jsonencode(var.app_name)} ${jsonencode(var.repository_url)} ${jsonencode(var.branch)} ${jsonencode(var.entrypoint)}"
    ]
  }

  connection {
    type        = "ssh"
    host        = var.vm_ip
    user        = "ubuntu"
    private_key = file(var.ssh_private_key_path)
    timeout     = "10m"
  }
}
