// The seed checks out a trusted master branch. No queue() calls here.
def services = ['auth', 'cart', 'inventory', 'notifications', 'orders',
                'payments', 'products', 'shipping', 'web', 'worker']
if (!(selected in services + ['all', 'chart'])) {
    throw new IllegalArgumentException('Unknown service')
}
def targets = selected == 'all' ? services : [selected]
targets.each { service ->
    pipelineJob("orderly-${service}") {
        description(service == 'chart' ? 'Update shared Helm files, keeping all image tags.' :
            "Build, test and promote only orderly-${service} from master.")
        parameters {
            booleanParam('PUBLISH', true, 'Publish to GHCR and GitOps after verification.')
        }
        definition {
            cpsScm {
                scm {
                    git {
                        remote {
                            url(repositoryUrl)
                            credentials('orderly-git')
                        }
                        branch('*/master')
                        if (service != 'chart') {
                            extensions {
                                pathRestriction {
                                    includedRegions("orderly-${service}/.*")
                                    excludedRegions('')
                                }
                            }
                        }
                    }
                }
                scriptPath('orderly-infra/jenkins/service.Jenkinsfile')
                lightweight(false)
            }
        }
        if (autoBuild && service != 'chart') {
            properties {
                pipelineTriggers {
                    triggers {
                        pollSCM {
                            scmpoll_spec('H/5 * * * *')
                            ignorePostCommitHooks(false)
                        }
                    }
                }
            }
        }
    }
}
