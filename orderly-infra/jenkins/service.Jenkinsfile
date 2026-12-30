pipeline {
    agent { label 'orderly-ci' }
    options {
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
        skipDefaultCheckout(true)
    }
    environment {
        IMAGE_REPOSITORY = 'ghcr.io/thanhmiracle/orderly'
        CHART = 'orderly-infra/helm/orderly'
    }
    stages {
        stage('Checkout') {
            steps {
                deleteDir()
                checkout scm
                script {
                    // Job identity is fixed by the seed, never supplied as a build parameter.
                    env.SERVICE = env.JOB_BASE_NAME.replaceFirst('^orderly-', '')
                    env.IMAGE_TAG = sh(script: 'git rev-parse HEAD', returnStdout: true).trim() + '-' + env.BUILD_NUMBER
                }
            }
        }
        stage('Validate Helm') {
            steps {
                sh '''
                    set -eu
                    helm lint --strict "$CHART" -f "$CHART/values-deploy.yaml"
                    mkdir -p dist
                    if [ "$SERVICE" = chart ]; then
                        bash orderly-infra/scripts/render.sh --check
                        helm package "$CHART" -d dist
                    else
                        test -f "orderly-$SERVICE/Dockerfile"
                        set -- --set image.onlyTagged=true --set-string "image.tags.$SERVICE=$IMAGE_TAG"
                    fi
                    helm template orderly "$CHART" -n orderly -f "$CHART/values-deploy.yaml" \
                        --set-string "image.repository=$IMAGE_REPOSITORY" "$@" > dist/orderly.yaml
                    kubeconform -strict -summary -kubernetes-version 1.33.0 dist/orderly.yaml
                '''
                archiveArtifacts artifacts: 'dist/*', fingerprint: true
            }
        }
        stage('Build and test one image') {
            when { expression { env.SERVICE != 'chart' } }
            steps {
                sh 'bash orderly-infra/scripts/images.sh build "$SERVICE"'
                sh 'bash orderly-infra/scripts/images.sh test "$SERVICE"'
            }
        }
        stage('Publish one image') {
            when { expression { params.PUBLISH && env.SERVICE != 'chart' } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'orderly-ghcr',
                    usernameVariable: 'REGISTRY_USER', passwordVariable: 'REGISTRY_TOKEN')]) {
                    sh '''
                        set +x
                        set -eu
                        export DOCKER_CONFIG=$(mktemp -d)
                        trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
                        printf '%s' "$REGISTRY_TOKEN" | docker login ghcr.io -u "$REGISTRY_USER" --password-stdin
                        bash orderly-infra/scripts/images.sh push "$SERVICE"
                    '''
                }
            }
        }
        stage('Promote to Argo CD') {
            when { expression { params.PUBLISH } }
            steps {
                withCredentials([gitUsernamePassword(credentialsId: 'orderly-git', gitToolName: 'Default')]) {
                    sh 'bash orderly-infra/scripts/promote.sh "$SERVICE"'
                }
            }
        }
    }
}
